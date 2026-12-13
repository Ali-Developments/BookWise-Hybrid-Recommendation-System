"""Demographic recommendations and user-disjoint ranking evaluation."""

from collections import Counter
from dataclasses import dataclass
import json
from math import ceil, isfinite, log2
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class DemographicConfig:
    """Control cohort boundaries, minimum evidence, and ranking shrinkage."""

    age_bands: tuple[tuple[int, int], ...] = (
        (5, 17), (18, 24), (25, 34), (35, 44), (45, 54), (55, 64), (65, 100),
    )
    min_cohort_users: int = 20
    min_cohort_ratings: int = 30
    min_book_ratings: int = 2
    prior_strength: float = 10.0

    def __post_init__(self):
        next_age = 5
        for low, high in self.age_bands:
            if not isinstance(low, int) or not isinstance(high, int) or low != next_age or high < low:
                raise ValueError("Age bands must cover ages 5–100 in contiguous integer ranges.")
            next_age = high + 1
        if next_age != 101:
            raise ValueError("Age bands must cover ages 5–100.")
        for minimum in (self.min_cohort_users, self.min_cohort_ratings, self.min_book_ratings):
            if not isinstance(minimum, int) or isinstance(minimum, bool) or minimum < 1:
                raise ValueError("Support thresholds must be positive integers.")
        if not isfinite(self.prior_strength) or self.prior_strength <= 0:
            raise ValueError("Prior strength must be positive and finite.")

    def age_group(self, value):
        """Return an age-band label for a whole valid age, or None."""
        if isinstance(value, (bool, np.bool_)):
            return None
        try:
            age = float(value)
        except (TypeError, ValueError, OverflowError):
            return None
        if age.is_integer():
            for low, high in self.age_bands:
                if low <= age <= high:
                    return f"{low}-{high}"
        return None


def location_key(value):
    """Accept a complete three-part location and normalize only case and edge spaces."""
    if not isinstance(value, str):
        return None
    parts = [part.strip().casefold() for part in value.split(",")]
    placeholders = {"", "null", "n/a", "na", "unknown", "none"}
    if len(parts) != 3 or any(part in placeholders for part in parts):
        return None
    return ", ".join(parts)


def load_processed(folder: Path):
    """Load the prepared tables in Books, Users, Ratings order using manifest types."""
    manifest = json.loads((folder / "export_manifest.json").read_text(encoding="utf-8"))
    tables = []
    for name, filename in (
        ("Books", "books_clean.csv"), ("Users", "users_clean.csv"), ("Ratings", "ratings_clean.csv"),
    ):
        entry = manifest["tables"][name]
        frame = pd.read_csv(folder / filename, dtype=entry["dtypes"], encoding="utf-8",
                            keep_default_na=False, na_values=[""])
        if list(frame.columns) != entry["columns"] or len(frame) != entry["output_rows"]:
            raise ValueError(f"Unexpected processed schema or row count for {name}.")
        tables.append(frame)
    return tuple(tables)


def user_profiles(users, config):
    """Build matching keys alongside user IDs, preserving the source tables."""
    age_labels = {age: config.age_group(age) for age in range(5, 101)}
    locations = {value: location_key(value) for value in users["Location"].dropna().unique()}
    return pd.DataFrame({
        "User-ID": users["User-ID"],
        "Age-Group": users["Age-Clean"].map(age_labels),
        "Location-Key": users["Location"].map(locations),
    })


def split_users(users, *, test_fraction=0.2, seed=42):
    """Return disjoint training and test IDs from the full registered population."""
    unique_ids = sorted(users["User-ID"].dropna().unique())
    if not 0 < test_fraction < 1 or len(unique_ids) < 2:
        raise ValueError("The split requires at least two users and a fraction between 0 and 1.")
    shuffled = np.random.default_rng(seed).permutation(unique_ids)
    test_count = min(len(shuffled) - 1, ceil(len(shuffled) * test_fraction))
    return frozenset(shuffled[test_count:]), frozenset(shuffled[:test_count])


def catalog_explicit(books, users, ratings):
    """Select valid explicit ratings with exact catalog and user matches."""
    valid = (
        ratings["Book-Rating"].isin(range(1, 11))
        & ratings["ISBN"].isin(books["ISBN"].dropna())
        & ratings["User-ID"].isin(users["User-ID"].dropna())
    )
    return ratings.loc[valid, ["User-ID", "ISBN", "Book-Rating"]]


class RankedBook(NamedTuple):
    isbn: str
    score: float
    supporting_ratings: int
    mean_rating: float


class DemographicRecommender:
    """Aggregate catalog ratings once and serve ranked cohort results."""

    METADATA = {
        "Book-Title": "title",
        "Book-Author": "author",
        "Publisher": "publisher",
        "Publication-Year-Clean": "publication_year",
    }

    def __init__(self, books, users, ratings, config=DemographicConfig()):
        self.config = config
        self.catalog = books.set_index("ISBN", verify_integrity=True)
        if self.catalog.index.hasnans or not self.catalog.index.map(
            lambda isbn: isinstance(isbn, str) and bool(isbn.strip())
        ).all():
            raise ValueError("Catalog ISBNs must be nonempty strings.")
        self.users = users.set_index("User-ID", verify_integrity=True)
        if self.users.index.hasnans:
            raise ValueError("User IDs must be present.")
        training_ratings = ratings.loc[ratings["User-ID"].isin(self.users.index)]
        self.history = training_ratings.set_index("User-ID")["ISBN"].sort_index()
        explicit = catalog_explicit(books, users, training_ratings).merge(
            user_profiles(users, config), on="User-ID", validate="many_to_one",
        )
        if explicit.duplicated(["User-ID", "ISBN"]).any():
            raise ValueError("Training interactions must have unique user–ISBN keys.")
        self.training_rating_count = len(explicit)
        self.global_mean = float(explicit["Book-Rating"].mean()) if len(explicit) else None
        self.global_ranking = self._ranked(
            explicit.groupby("ISBN", sort=False)["Book-Rating"].agg(mean="mean", count="size").reset_index()
        )
        self.cohorts = {
            "age_location": self._fit_cohorts(explicit, ["Age-Group", "Location-Key"]),
            "age": self._fit_cohorts(explicit, ["Age-Group"]),
            "location": self._fit_cohorts(explicit, ["Location-Key"]),
        }

    def _ranked(self, stats):
        supported = stats.loc[stats["count"].ge(self.config.min_book_ratings)].copy()
        if supported.empty:
            return ()
        strength = self.config.prior_strength
        supported["score"] = (
            supported["count"] * supported["mean"] + strength * self.global_mean
        ) / (supported["count"] + strength)
        supported = supported.sort_values(["score", "count", "ISBN"], ascending=[False, False, True])
        return tuple(RankedBook(*row) for row in supported[["ISBN", "score", "count", "mean"]]
                     .itertuples(index=False, name=None))

    def _fit_cohorts(self, explicit, columns):
        support = explicit.groupby(columns, sort=False)["User-ID"].agg(users="nunique", ratings="size")
        eligible = support.loc[
            support["users"].ge(self.config.min_cohort_users)
            & support["ratings"].ge(self.config.min_cohort_ratings)
        ].reset_index()[columns]
        selected = explicit.merge(eligible, on=columns, validate="many_to_one")
        stats = (selected.groupby([*columns, "ISBN"], sort=False)["Book-Rating"]
                 .agg(mean="mean", count="size").reset_index())
        return {key: self._ranked(group) for key, group in stats.groupby(columns, sort=False)}

    def rank(self, *, age=None, location=None, user_id=None, top_n=10, exclude_seen=True):
        """Return fallback level, demographic key, and ranked ISBNs for a request."""
        if isinstance(top_n, bool) or not isinstance(top_n, int) or top_n < 1:
            raise ValueError("top_n must be a positive integer.")
        if user_id is not None and user_id in self.users.index:
            profile = self.users.loc[user_id]
            age = profile["Age-Clean"] if age is None else age
            location = profile["Location"] if location is None else location
        seen = set()
        if exclude_seen and user_id is not None and user_id in self.history.index:
            seen.update(self.history.loc[[user_id]])
        age_group = self.config.age_group(age)
        place = location_key(location)
        choices = (
            ("age_location", (age_group, place)),
            ("age", (age_group,)),
            ("location", (place,)),
        )
        for level, group in (*choices, ("global", ())):
            if None in group:
                continue
            ranking = self.global_ranking if level == "global" else self.cohorts[level].get(group, ())
            selected = []
            for book in ranking:
                if book.isbn not in seen:
                    selected.append(book)
                    if len(selected) == top_n:
                        break
            if selected:
                return level, " | ".join(group) if group else "All training users", selected
        return "none", None, []

    def recommend(self, **request):
        """Return ranked catalog records with scores, support, and fallback details."""
        level, group, ranking = self.rank(**request)
        results = []
        for book in ranking:
            row = self.catalog.loc[book.isbn]
            metadata = {
                output: row[column] if pd.notna(row[column]) else None
                for column, output in self.METADATA.items()
            }
            if metadata["publication_year"] is not None:
                metadata["publication_year"] = int(metadata["publication_year"])
            results.append({
                "isbn": book.isbn, **metadata, "score": float(book.score),
                "mean_rating": float(book.mean_rating),
                "supporting_ratings": int(book.supporting_ratings),
                "demographic_group": group, "fallback_level": level,
            })
        return results


def evaluate(model, books, test_users, test_ratings, *, k=10, relevance=7):
    """Evaluate binary top-K rankings for held-out users with catalog interactions."""
    if not model.users.index.intersection(test_users["User-ID"]).empty:
        raise ValueError("Test users overlap model training users.")
    if not 1 <= relevance <= 10 or k < 1:
        raise ValueError("Use a rating threshold from 1 to 10 and a positive K.")
    explicit = catalog_explicit(books, test_users, test_ratings)
    relevant = (explicit.loc[explicit["Book-Rating"].ge(relevance)]
                .groupby("User-ID", sort=False)["ISBN"].agg(set).to_dict())
    eligible = test_users.loc[test_users["User-ID"].isin(explicit["User-ID"])]
    profiles = user_profiles(test_users, model.config)
    age = profiles["Age-Group"].notna()
    location = profiles["Location-Key"].notna()
    fallback = Counter()
    recommended_items = set()
    metrics = []
    total_recommendations = 0
    for user_id, user_location, user_age in eligible[
        ["User-ID", "Location", "Age-Clean"]
    ].itertuples(index=False, name=None):
        level, _, ranking = model.rank(age=user_age, location=user_location, top_n=k)
        fallback[level] += 1
        total_recommendations += len(ranking)
        recommended_items.update(book.isbn for book in ranking)
        targets = relevant.get(user_id)
        if targets and ranking:
            hits = [book.isbn in targets for book in ranking]
            dcg = sum(hit / log2(position + 2) for position, hit in enumerate(hits))
            ideal = sum(1 / log2(position + 2) for position in range(min(k, len(targets))))
            metrics.append((sum(hits) / k, sum(hits) / len(targets), dcg / ideal))
    precision, recall, ndcg = np.mean(metrics, axis=0).tolist() if metrics else (None, None, None)
    return {
        "k": k, "relevance": relevance, "test_users": len(test_users),
        "test_demographics": {"both": int((age & location).sum()), "age_only": int((age & ~location).sum()),
                              "location_only": int((~age & location).sum()), "neither": int((~age & ~location).sum())},
        "eligible_users": len(eligible), "users_with_relevant_books": len(relevant),
        "metric_users": len(metrics),
        "recommendation_coverage": (len(eligible) - fallback["none"]) / len(eligible) if len(eligible) else 0,
        "catalog_coverage": len(recommended_items) / len(model.catalog) if len(model.catalog) else 0,
        "average_count": total_recommendations / len(eligible) if len(eligible) else 0,
        "precision": precision, "recall": recall, "ndcg": ndcg,
        "fallback_counts": dict(fallback),
    }
