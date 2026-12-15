"""Build and use one read-only serving snapshot per worker."""

from collections import defaultdict
from types import MappingProxyType

import pandas as pd

from src.recommenders.collaborative import CollaborativeRecommender
from src.recommenders.content_based import ContentBasedRecommender
from src.recommenders.demographic import DemographicRecommender, load_processed
from src.recommenders.hybrid import HybridRecommender, HybridRequest
from src.recommenders.knowledge_based import KnowledgeBasedRecommender, KnowledgeQuery
from src.recommenders.matrix_factorization import ExplicitMatrixFactorization

from .config import Settings
from .schemas import Constraints, HybridQuery, KnowledgeQueryBody, RatingQuery


class ServiceError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def knowledge_query(constraints: Constraints) -> KnowledgeQuery:
    options = constraints.model_dump()
    options["preferred_authors"] = tuple(options["preferred_authors"])
    options["preferred_publishers"] = tuple(options["preferred_publishers"])
    return KnowledgeQuery(**options)


class RecommendationService:
    @classmethod
    def load(cls, settings: Settings):
        return cls(*load_processed(settings.processed_dir), enable_rating_model=settings.enable_rating_model)

    def __init__(self, books, users, ratings, *, enable_rating_model=True):
        self.isbns = frozenset(books["ISBN"])
        # Retained read-only for account profiles (titles/authors/cover) and catalog browsing.
        self.books = books
        catalog = books[["ISBN", "Book-Title", "Book-Author"]].copy()
        catalog["Publisher"] = books["Publisher"] if "Publisher" in books.columns else None
        catalog["Publication-Year-Clean"] = (
            books["Publication-Year-Clean"] if "Publication-Year-Clean" in books.columns else pd.NA
        )
        catalog["Image-URL-M"] = books["Image-URL-M"] if "Image-URL-M" in books.columns else None
        catalog["title_search"] = catalog["Book-Title"].fillna("").str.casefold()
        catalog["author_search"] = catalog["Book-Author"].fillna("").str.casefold()
        catalog["isbn_search"] = catalog["ISBN"].fillna("").str.casefold()
        self.catalog = catalog
        self.cover_by_isbn = MappingProxyType(
            {isbn: (cover if isinstance(cover, str) and cover.strip() else None)
             for isbn, cover in catalog[["ISBN", "Image-URL-M"]].itertuples(index=False, name=None)}
        )
        profiles = {}
        for raw_id, age, location in users[["User-ID", "Age-Clean", "Location"]].itertuples(index=False, name=None):
            user_id = int(raw_id)
            if user_id < 1 or str(user_id) != str(raw_id) or user_id in profiles:
                raise ValueError("Processed user IDs must be canonical positive integers.")
            profiles[user_id] = (
                int(age) if pd.notna(age) else None,
                location if isinstance(location, str) and location.strip() else None,
            )
        self.profiles = MappingProxyType(profiles)
        self.interaction_count = len(ratings)
        known_users = ratings["User-ID"].isin(users["User-ID"])
        history = defaultdict(set)
        for raw_id, isbn in ratings.loc[known_users, ["User-ID", "ISBN"]].itertuples(index=False, name=None):
            history[int(raw_id)].add(isbn)
        self.history = MappingProxyType({user_id: frozenset(isbns) for user_id, isbns in history.items()})
        matched = ratings.loc[
            known_users & ratings["ISBN"].isin(self.isbns), ["User-ID", "ISBN", "Book-Rating"]
        ]
        explicit = matched.loc[matched["Book-Rating"].isin(range(1, 11))].copy()
        explicit["User-ID"] = explicit["User-ID"].astype("int64")
        collaborative = CollaborativeRecommender(explicit)
        self.rating_model = None
        if enable_rating_model:
            self.rating_model = ExplicitMatrixFactorization(
                explicit, factors=16, lr=.005, reg=.1, epochs=30, seed=42,
            )
            self.rating_model.fit()
        self.knowledge = KnowledgeBasedRecommender(books)
        self.hybrid = HybridRecommender(
            catalog=books, knowledge=self.knowledge,
            content=ContentBasedRecommender(books), collaborative=collaborative,
            matrix_factorization=self.rating_model,
            demographic=DemographicRecommender(books, users, matched),
        )

    def _profile(self, user_id):
        if user_id is None:
            return None, None
        if user_id not in self.profiles:
            raise ServiceError(404, "unknown_user", "The requested user is not registered.")
        return self.profiles[user_id]

    def _require_isbn(self, isbn):
        if isbn not in self.isbns:
            raise ServiceError(404, "unknown_isbn", "The requested ISBN is not in the catalog.")

    def _require_isbns(self, isbns):
        """Every ISBN a request references must exist in the loaded catalog."""
        for isbn in isbns:
            self._require_isbn(isbn)

    def _check_output(self, items, excluded):
        seen = set()
        for item in items:
            isbn = item["isbn"]
            if isbn not in self.isbns or isbn in excluded or isbn in seen:
                raise RuntimeError("A recommender violated the serving ISBN invariant.")
            seen.add(isbn)

    def recommend_hybrid(self, query: HybridQuery):
        saved_age, saved_location = self._profile(query.user_id)
        if query.query_isbn is not None:
            self._require_isbn(query.query_isbn)
        history = query.history or {}
        self._require_isbns(history)
        self._require_isbns(query.exclude_isbns)
        excluded = self.history.get(query.user_id, frozenset()).union(query.exclude_isbns)
        result = self.hybrid.recommend(HybridRequest(
            user_id=query.user_id, age=query.age if query.age is not None else saved_age,
            location=query.location if query.location is not None else saved_location,
            query_isbn=query.query_isbn, history=history or None, top_n=query.top_n,
            seen_isbns=tuple(excluded),
            knowledge_query=knowledge_query(query.constraints) if query.constraints else None,
        ))
        items = result["items"]
        final_exclusions = excluded.union(history)
        if query.query_isbn is not None:
            final_exclusions = final_exclusions.union((query.query_isbn,))
        self._check_output(items, final_exclusions)
        return {"items": items, "scenario": result["scenario"], "strategy": result["strategy"],
                "reason": None if items else "no_candidates"}

    def recommend_knowledge(self, query: KnowledgeQueryBody):
        self._profile(query.user_id)
        self._require_isbns(query.exclude_isbns)
        excluded = self.history.get(query.user_id, frozenset()).union(query.exclude_isbns)
        items = self.knowledge.recommend(
            knowledge_query(query.constraints), top_n=query.top_n, exclude_isbns=excluded,
        )
        self._check_output(items, excluded)
        return {"items": items, "reason": None if items else "no_candidates"}

    def predict_rating(self, query: RatingQuery):
        self._profile(query.user_id)
        self._require_isbn(query.isbn)
        if self.rating_model is None:
            raise ServiceError(503, "prediction_disabled", "Rating prediction is disabled.")
        rating = self.rating_model.predict_rating(query.user_id, query.isbn)
        if rating is None:
            raise ServiceError(404, "rating_unavailable", "The model cannot score this reader and book.")
        return {"user_id": query.user_id, "isbn": query.isbn, "rating": rating,
                "model": "explicit_matrix_factorization"}

    def _catalog_item(self, row) -> dict:
        d = row._asdict() if hasattr(row, "_asdict") else dict(row)
        year = d.get("Publication-Year-Clean")
        year_value = int(year) if pd.notna(year) else None
        cover = d.get("Image-URL-M")
        title = d.get("Book-Title")
        author = d.get("Book-Author")
        publisher = d.get("Publisher")
        return {
            "isbn": d.get("ISBN"),
            "title": title if pd.notna(title) else None,
            "author": author if pd.notna(author) else None,
            "publisher": publisher if pd.notna(publisher) else None,
            "publication_year": year_value,
            "cover_url": cover if isinstance(cover, str) and cover.strip() else None,
        }

    def browse_catalog(self, *, q: str | None = None, page: int = 1, page_size: int = 12):
        frame = self.catalog
        query = (q or "").strip()
        if query:
            needle = query.casefold()
            mask = (
                frame["title_search"].str.contains(needle, regex=False)
                | frame["author_search"].str.contains(needle, regex=False)
                | frame["isbn_search"].str.contains(needle, regex=False)
            )
            frame = frame.loc[mask]
        total = int(len(frame))
        total_pages = max(1, (total + page_size - 1) // page_size)
        safe_page = min(max(page, 1), total_pages)
        start = (safe_page - 1) * page_size
        end = start + page_size
        items = [self._catalog_item(row) for row in frame.iloc[start:end].to_dict(orient="records")]
        return {
            "items": items,
            "page": safe_page,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
            "query": query or None,
        }

    def info(self):
        models = ["knowledge_based", "content_tfidf", "explicit_item_cf", "demographic", "hybrid_rrf"]
        if self.rating_model is not None:
            models.append("explicit_matrix_factorization")
        return {"catalog_size": len(self.isbns), "registered_users": len(self.profiles),
                "observed_interactions": self.interaction_count, "models": models,
                "rating_prediction": self.rating_model is not None,
                "hybrid_strategy": self.hybrid.config.strategy}
