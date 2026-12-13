"""Compare frozen demographic rankings with training-only explicit popularity."""

import json
from math import log2
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd

from src.recommenders.demographic import (
    DemographicConfig, DemographicRecommender, catalog_explicit, load_processed, split_users,
)


def popularity(explicit, *, minimum, k):
    """Rank exact catalog items by explicit rating count, then ascending ISBN."""
    counts = explicit.groupby("ISBN").size().rename("count").reset_index()
    return counts.loc[counts["count"].ge(minimum)].sort_values(
        ["count", "ISBN"], ascending=[False, True],
    ).head(k)["ISBN"].tolist()


def summarize(rows, label, k, catalog_size):
    all_lists = [row[label] for row in rows]
    metrics = []
    for row in rows:
        targets = row["targets"]
        if not targets or not row["demographic"] or not row["popularity"]:
            continue
        hits = [isbn in targets for isbn in row[label]]
        dcg = sum(hit / log2(position + 2) for position, hit in enumerate(hits))
        ideal = sum(1 / log2(position + 2) for position in range(min(k, len(targets))))
        metrics.append((sum(hits) / k, sum(hits) / len(targets), dcg / ideal))
    return {
        "eligible": len(rows), "paired_metric_users": len(metrics),
        "recommendation_coverage": sum(bool(items) for items in all_lists) / len(rows),
        "catalog_coverage": len({isbn for items in all_lists for isbn in items}) / catalog_size,
        "mean_count": sum(map(len, all_lists)) / len(rows),
        **{name: sum(values) / len(metrics) for name, values in zip(
            ("precision", "recall", "ndcg"), zip(*metrics),
        )},
    }


def main():
    assert Path(sys.prefix).resolve() == (ROOT / ".venv").resolve()
    books, users, ratings = load_processed(ROOT / "data" / "processed")
    config, k, relevance = DemographicConfig(), 10, 7
    train_ids, test_ids = split_users(users, seed=42)
    assert (len(train_ids), len(test_ids)) == (223086, 55772)
    assert train_ids.isdisjoint(test_ids)
    train_users = users.loc[users["User-ID"].isin(train_ids)]
    test_users = users.loc[users["User-ID"].isin(test_ids)]
    training = ratings.loc[ratings["User-ID"].isin(train_ids)]
    heldout = ratings.loc[ratings["User-ID"].isin(test_ids)]
    assert (len(training), len(heldout)) == (908798, 240982)
    assert set(training["User-ID"]).isdisjoint(heldout["User-ID"])
    explicit = catalog_explicit(books, train_users, training)
    assert len(explicit) == 297590 and set(explicit["User-ID"]).isdisjoint(test_ids)
    ranking = popularity(explicit, minimum=config.min_book_ratings, k=k)
    model = DemographicRecommender(books, train_users, training, config)
    assert model.training_rating_count == len(explicit)
    assert model.global_mean == float(explicit["Book-Rating"].mean())
    assert model.users.index.intersection(test_ids).empty

    # All rankers are fit before any held-out relevance judgments are created.
    observed = catalog_explicit(books, test_users, heldout)
    eligible = test_users.loc[test_users["User-ID"].isin(observed["User-ID"])]
    relevant = (observed.loc[observed["Book-Rating"].ge(relevance)]
                .groupby("User-ID")["ISBN"].agg(set).to_dict())
    assert (len(eligible), len(relevant)) == (13768, 11507)
    rows = []
    for user_id, age, location in eligible[["User-ID", "Age-Clean", "Location"]].itertuples(index=False, name=None):
        level, _, recommendations = model.rank(age=age, location=location, top_n=k)
        rows.append({"level": level, "targets": relevant.get(user_id),
                     "demographic": [book.isbn for book in recommendations], "popularity": ranking})
    catalog = set(books["ISBN"])
    assert set(ranking) <= catalog and len(set(ranking)) == len(ranking) == k
    assert all(set(row["demographic"]) <= catalog and len(row["demographic"]) <= k for row in rows)
    groups = {"all": rows}
    groups.update({level: [row for row in rows if row["level"] == level]
                   for level in ("age_location", "age", "location", "global")})
    assert sum(len(group) for level, group in groups.items() if level != "all") == len(rows)
    results = {level: {name: summarize(group, name, k, len(catalog))
                       for name in ("demographic", "popularity")} for level, group in groups.items()}
    assert [len(groups[level]) for level in ("age_location", "age", "location", "global")] == [796, 7403, 2083, 3486]
    # Preserve and check the previously published default metrics.
    for name, expected in (("precision", 0.0028504388633), ("recall", 0.0064233277934),
                           ("ndcg", 0.0050365169853)):
        assert abs(results["all"]["demographic"][name] - expected) < 1e-12
    print(json.dumps({"training_explicit": len(explicit), "popularity_top": ranking,
                      "catalog_size": len(catalog), "results": results}, indent=2))


if __name__ == "__main__":
    main()
