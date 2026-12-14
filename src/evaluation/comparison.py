"""Paired warm and cold ranking benchmarks on fixed Book-Crossing holdouts."""

from collections import Counter
from math import log2
from time import perf_counter

import numpy as np
import pandas as pd

from src.recommenders.collaborative import CollaborativeRecommender, split_interactions
from src.recommenders.content_based import ContentBasedRecommender
from src.recommenders.demographic import DemographicRecommender, split_users
from src.recommenders.hybrid import HybridRecommender, HybridRequest
from src.recommenders.matrix_factorization import ExplicitMatrixFactorization, ImplicitMatrixFactorization


def measured(factory):
    start = perf_counter()
    result = factory()
    return result, perf_counter() - start


def ranking_metrics(rankings, targets, catalog_size, *, k=10):
    """Macro scores over every target-bearing request, including empty results."""
    values = []
    union = set()
    for ranking, relevant in zip(rankings, targets, strict=True):
        assert relevant and len(ranking) <= k and len(set(ranking)) == len(ranking)
        union.update(ranking)
        hits = [isbn in relevant for isbn in ranking]
        ideal = sum(1 / log2(i + 2) for i in range(min(k, len(relevant))))
        dcg = sum(hit / log2(i + 2) for i, hit in enumerate(hits))
        average_precision = sum(sum(hits[: i + 1]) / (i + 1)
                                for i, hit in enumerate(hits) if hit) / min(k, len(relevant))
        values.append([sum(hits) / k, sum(hits) / len(relevant), dcg / ideal, average_precision])
    if not values:
        raise ValueError("There are no target-bearing requests.")
    result = dict(zip(("precision", "recall", "ndcg", "map"), np.mean(values, axis=0).tolist()))
    return {**result, "requests": len(values), "catalog_coverage": len(union) / catalog_size,
            "request_coverage": sum(bool(ranking) for ranking in rankings) / len(values),
            "mean_count": sum(map(len, rankings)) / len(values)}


def measure_rankers(rankers, requests, catalog):
    """Use the same readers, relevance sets and exclusions for each ranker."""
    outputs = {}
    for name, predict in rankers.items():
        rankings, targets, elapsed = [], [], []
        for user, history, profile, relevant in requests:
            start = perf_counter()
            ranked = [row["isbn"] for row in predict(user, history, profile)]
            elapsed.append(perf_counter() - start)
            assert set(ranked) <= catalog and set(ranked).isdisjoint(history)
            rankings.append(ranked)
            targets.append(relevant)
        outputs[name] = {**ranking_metrics(rankings, targets, len(catalog)),
                         "latency_ms": float(1000 * np.mean(elapsed))}
    return outputs


def rating_metrics(heldout, cf, factorizer, mean):
    """Report coverage and RMSE/MAE on available and shared prediction pairs."""
    truth, rows = [], []
    for user, isbn, score in heldout[["User-ID", "ISBN", "Book-Rating"]].itertuples(index=False, name=None):
        truth.append(score)
        rows.append([mean, cf.predict_rating(int(user), isbn), factorizer.predict_rating(int(user), isbn)])
    predicted = np.asarray(rows, dtype=float)
    actual = np.asarray(truth)
    shared = np.isfinite(predicted).all(axis=1)
    result = {}
    for index, name in enumerate(("Training mean", "Item CF", "Explicit MF")):
        valid = np.isfinite(predicted[:, index])
        result[name] = {"coverage": float(valid.mean())}
        for selection, label in ((valid, "available"), (shared, "shared")):
            errors = predicted[selection, index] - actual[selection]
            result[name][label] = {"pairs": len(errors), "rmse": float(np.sqrt(np.mean(errors**2))),
                                   "mae": float(np.mean(np.abs(errors)))}
    return result


def run_warm(books, matched, content, *, sample=240):
    """Compare matched explicit and implicit warm holdouts in separate tracks."""
    catalog = set(books["ISBN"])
    result = {}
    for signal in ("explicit", "implicit"):
        explicit = signal == "explicit"
        rows = matched.loc[matched["Book-Rating"].gt(0).eq(explicit)].copy()
        rows["User-ID"] = rows["User-ID"].astype("int64")
        train, test = split_interactions(rows, seed=42, holdout=.2, min_train=2)
        assert train.merge(test, on=["User-ID", "ISBN"]).empty
        cf, cf_seconds = measured(lambda: CollaborativeRecommender(train, signal=signal))
        if explicit:
            mf = ExplicitMatrixFactorization(train, factors=16, lr=.005, reg=.1, epochs=30, seed=42)
        else:
            mf = ImplicitMatrixFactorization(train, factors=16, alpha=20, reg=.1, iterations=8, seed=42)
        _, mf_seconds = measured(mf.fit)
        assert all(not mf.has_interaction(int(user), isbn)
                   for user, isbn in test[["User-ID", "ISBN"]].itertuples(index=False, name=None))
        engine = HybridRecommender(collaborative=cf, matrix_factorization=mf, content=content)
        held = test.loc[test["Book-Rating"].ge(7)] if explicit else test
        relevant = held.groupby("User-ID")["ISBN"].agg(set)
        counts = rows.groupby("User-ID").size()
        eligible = relevant.index.intersection(counts[counts.ge(5)].index)
        sampled = np.random.default_rng(42).choice(sorted(eligible), min(sample, len(eligible)), replace=False)
        requests = [(int(user), cf.user_history(int(user)), None, relevant[user]) for user in sampled]
        rankers = {
            "Popularity": lambda user, history, _: cf.popularity(top_n=10, exclude_isbns=history),
            "Content": lambda user, history, _: content.recommend_for_history(
                history if explicit else tuple(history), top_n=10, exclude_isbns=history),
            "Item CF": lambda user, history, _: cf.recommend(user_id=user, top_n=10, fallback=False),
            "Matrix factorization": lambda user, history, _: mf.recommend(user_id=user, top_n=10, fallback=False),
            "Hybrid RRF": lambda user, history, _: engine.recommend(HybridRequest(user_id=user))["items"],
        }
        scores = measure_rankers(rankers, requests, catalog)
        result[signal] = {"training_rows": len(train), "test_rows": len(test), "eligible": len(eligible),
                          "cf_seconds": cf_seconds, "mf_seconds": mf_seconds,
                          "cf_mib": cf.memory_bytes / 1024**2, "mf_mib": mf.memory_bytes / 1024**2,
                          "ranking": scores}
        if explicit:
            probe = test.sample(n=min(5000, len(test)), random_state=42)
            result[signal]["rating"] = rating_metrics(probe, cf, mf, float(train["Book-Rating"].mean()))
        del rankers, engine, mf, cf
    return result


def run_cold_users(books, users, matched, content, *, sample=240):
    """Compare cold-profile rankings without using any held-out user interaction in training."""
    train_ids, test_ids = split_users(users, seed=42)
    assert not train_ids & test_ids
    train_users = users.loc[users["User-ID"].isin(train_ids)]
    explicit = matched.loc[matched["Book-Rating"].gt(0)]
    train = explicit.loc[explicit["User-ID"].isin(train_ids)]
    held = explicit.loc[explicit["User-ID"].isin(test_ids) & explicit["Book-Rating"].ge(7)]
    assert set(train["User-ID"]).isdisjoint(held["User-ID"])
    catalog = set(books["ISBN"])
    demographic, seconds = measured(lambda: DemographicRecommender(books, train_users, train))
    counts = Counter(train["ISBN"])
    popularity = [{"isbn": isbn} for isbn in sorted(counts, key=lambda isbn: (-counts[isbn], isbn))
                  if counts[isbn] >= 2][:10]
    provider = _ColdPopularity(counts)
    engine = HybridRecommender(content=content, demographic=demographic, popularity=provider)
    relevant = held.groupby("User-ID")["ISBN"].agg(set)
    sampled = np.random.default_rng(42).choice(sorted(relevant.index), min(sample, len(relevant)), replace=False)
    profiles = users.set_index("User-ID")
    requests = []
    for user in sampled:
        row = profiles.loc[user]
        age = int(row["Age-Clean"]) if pd.notna(row["Age-Clean"]) else None
        location = row["Location"] if pd.notna(row["Location"]) and row["Location"].strip() else None
        requests.append((user, {}, (age, location), relevant[user]))
    rankers = {
        "Popularity": lambda user, seen, profile: popularity,
        "Demographic": lambda user, seen, profile: demographic.recommend(age=profile[0], location=profile[1]),
        "Hybrid RRF": lambda user, seen, profile: engine.recommend(
            HybridRequest(age=profile[0], location=profile[1]))["items"],
    }
    return {"training_rows": len(train), "eligible": len(relevant), "demographic_seconds": seconds,
            "ranking": measure_rankers(rankers, requests, catalog)}


class _ColdPopularity:
    def __init__(self, counts):
        self.ranking = [(isbn, counts[isbn]) for isbn in sorted(counts, key=lambda isbn: (-counts[isbn], isbn))
                        if counts[isbn] >= 2]

    def popularity(self, *, top_n, exclude_isbns):
        selected = []
        for isbn, score in self.ranking:
            if isbn not in exclude_isbns:
                selected.append({"isbn": isbn, "score": score})
                if len(selected) == top_n:
                    break
        return selected
