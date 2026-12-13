"""Constraint and preference matching over verified Book-Crossing metadata."""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd


def match_key(value):
    """Normalize case and whitespace for lookup while preserving stored text."""
    if not isinstance(value, str):
        return ""
    return " ".join(value.casefold().split())


@dataclass(frozen=True)
class KnowledgeQuery:
    """Required catalog filters and optional author and publisher preferences."""

    author: str | None = None
    publisher: str | None = None
    title_contains: str | None = None
    year_from: int | None = None
    year_to: int | None = None
    preferred_authors: tuple[str, ...] = ()
    preferred_publishers: tuple[str, ...] = ()

    def __post_init__(self):
        for value in (self.author, self.publisher, self.title_contains):
            if value is not None and not match_key(value):
                raise ValueError("Text constraints must contain a nonempty string.")
        for value in (self.year_from, self.year_to):
            if value is not None and (type(value) is not int or not 1450 <= value <= 2026):
                raise ValueError("Publication bounds must be integer years from 1450 to 2026.")
        if self.year_from is not None and self.year_to is not None and self.year_from > self.year_to:
            raise ValueError("The earliest year must not exceed the latest year.")
        for preferences in (self.preferred_authors, self.preferred_publishers):
            if not isinstance(preferences, tuple) or any(not match_key(value) for value in preferences):
                raise ValueError("Preferences must be tuples of nonempty strings.")
        if not any((self.author, self.publisher, self.title_contains, self.year_from,
                    self.year_to, self.preferred_authors, self.preferred_publishers)):
            raise ValueError("Specify a catalog constraint or preference.")


class KnowledgeBasedRecommender:
    """Filter a catalog by required facts, then rank matches by optional preferences."""

    SCHEMA = {
        "ISBN": "string",
        "Book-Title": "string",
        "Book-Author": "string",
        "Publisher": "string",
        "Publication-Year-Clean": "Int64",
        "Metadata-Alignment-Suspect": "bool",
    }

    @classmethod
    def from_processed(cls, folder: Path):
        """Load only the fields used by this phase from the processed catalog."""
        books = pd.read_csv(folder / "books_clean.csv", usecols=list(cls.SCHEMA),
                            dtype=cls.SCHEMA, keep_default_na=False, na_values=[""], encoding="utf-8")
        return cls(books)

    def __init__(self, books):
        isbn = books["ISBN"]
        if isbn.duplicated().any() or not isbn.map(
            lambda value: isinstance(value, str) and bool(value.strip())
        ).all():
            raise ValueError("Catalog ISBNs must be unique nonempty strings.")
        metadata_flag = books["Metadata-Alignment-Suspect"]
        if metadata_flag.isna().any() or not pd.api.types.is_bool_dtype(metadata_flag):
            raise ValueError("Catalog metadata review flags must be boolean.")
        title = books["Book-Title"].map(match_key)
        usable = ~metadata_flag & title.ne("")
        self.catalog = books.loc[usable, list(self.SCHEMA)].drop(
            columns="Metadata-Alignment-Suspect",
        ).reset_index(drop=True)
        self.titles = self.catalog["Book-Title"].map(match_key)
        self.authors = self.catalog["Book-Author"].map(match_key)
        self.publishers = self.catalog["Publisher"].map(match_key)

    def recommend(self, query: KnowledgeQuery, *, top_n=10, exclude_isbns=()):
        """Return up to top_n matching records, with exact exclusions and match reasons."""
        if type(top_n) is not int or top_n < 1:
            raise ValueError("top_n must be a positive integer.")
        matches = ~self.catalog["ISBN"].isin(exclude_isbns)
        requirements = []
        for name, expected, keys in (
            ("author", query.author, self.authors), ("publisher", query.publisher, self.publishers),
        ):
            if expected is not None:
                matches &= keys.eq(match_key(expected))
                requirements.append(name)
        if query.title_contains is not None:
            matches &= self.titles.str.contains(match_key(query.title_contains), regex=False)
            requirements.append("title phrase")
        years = self.catalog["Publication-Year-Clean"]
        if query.year_from is not None:
            matches &= years.ge(query.year_from).fillna(False)
            requirements.append("earliest year")
        if query.year_to is not None:
            matches &= years.le(query.year_to).fillna(False)
            requirements.append("latest year")

        candidates = self.catalog.loc[matches].copy()
        author_keys = {match_key(value) for value in query.preferred_authors}
        publisher_keys = {match_key(value) for value in query.preferred_publishers}
        candidates["preferred_author"] = self.authors.loc[matches].isin(author_keys)
        candidates["preferred_publisher"] = self.publishers.loc[matches].isin(publisher_keys)
        candidates["preference_score"] = (candidates["preferred_author"].astype(int)
                                           + candidates["preferred_publisher"].astype(int))
        if not requirements:
            candidates = candidates.loc[candidates["preference_score"].gt(0)]
        ranked = candidates.sort_values(["preference_score", "ISBN"], ascending=[False, True]).head(top_n)
        results = []
        for isbn, title, author, publisher, year, author_hit, publisher_hit, score in ranked.itertuples(
            index=False, name=None,
        ):
            preferences = [name for name, hit in (("author", author_hit), ("publisher", publisher_hit)) if hit]
            results.append({
                "isbn": isbn, "title": title, "author": author if pd.notna(author) else None,
                "publisher": publisher if pd.notna(publisher) else None,
                "publication_year": int(year) if pd.notna(year) else None,
                "preference_score": int(score),
                "matched_constraints": list(requirements), "matched_preferences": preferences,
            })
        return results
