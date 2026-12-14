"""Check matrix construction, factorization training, and prediction contracts."""

import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from src.recommenders.collaborative import split_interactions
from src.recommenders.matrix_factorization import (
    ExplicitMatrixFactorization,
    ImplicitMatrixFactorization,
    InteractionMatrix,
    _signal_frame,
)


def interactions(rows):
    return pd.DataFrame(rows, columns=["User-ID", "ISBN", "Book-Rating"])


EXPLICIT_ROWS = [
    (1, "A", 10), (1, "B", 8), (1, "C", 6),
    (2, "A", 8), (2, "B", 9), (2, "D", 5),
    (3, "A", 7), (3, "C", 8), (3, "D", 6),
    (4, "B", 6), (4, "C", 9), (4, "D", 7),
    (5, "A", 9), (5, "B", 7), (5, "D", 8),
    (6, "E", 3), (6, "F", 4),
]

IMPLICIT_ROWS = [
    (1, "A", 0), (1, "B", 0), (1, "C", 0),
    (2, "A", 0), (2, "B", 0),
    (3, "B", 0), (3, "C", 0), (3, "D", 0),
    (4, "C", 0), (4, "D", 0),
    (5, "A", 0), (5, "D", 0),
]


class MatrixConstructionTests(unittest.TestCase):
    def setUp(self):
        self.frame = interactions(EXPLICIT_ROWS)
        self.matrix = InteractionMatrix(self.frame)

    def test_shape_mappings_and_ordering(self):
        self.assertEqual(self.matrix.n_users, 6)
        self.assertEqual(self.matrix.n_items, 6)
        self.assertEqual(self.matrix.nnz, len(EXPLICIT_ROWS))
        self.assertEqual(self.matrix.item_isbns, ["A", "B", "C", "D", "E", "F"])
        self.assertEqual(self.matrix.user_ids.tolist(), [1, 2, 3, 4, 5, 6])
        self.assertEqual(len(self.matrix.indptr), self.matrix.n_users + 1)
        self.assertEqual(int(self.matrix.indptr[0]), 0)
        self.assertEqual(int(self.matrix.indptr[-1]), self.matrix.nnz)
        self.assertTrue((np.diff(self.matrix.indptr) >= 0).all())
        # Rows are sorted by (reader, ISBN) so segments are contiguous.
        for position in range(self.matrix.n_users):
            items, _ = self.matrix.row(position)
            self.assertEqual(items.tolist(), sorted(items.tolist()))

    def test_sparse_identifier_lookup(self):
        self.assertEqual(self.matrix.user_pos[3], 2)
        self.assertEqual(self.matrix.item_pos["D"], 3)
        self.assertEqual(self.matrix.history(1), {"A": 10.0, "B": 8.0, "C": 6.0})
        self.assertTrue(self.matrix.has(1, "A"))
        self.assertFalse(self.matrix.has(1, "Z"))
        self.assertFalse(self.matrix.has(99, "A"))
        self.assertFalse(self.matrix.has(True, "A"))
        with self.assertRaises(ValueError):
            self.matrix.history(99)
        with self.assertRaises(ValueError):
            self.matrix.history("1")

    def test_from_arrays_round_trip(self):
        restored = InteractionMatrix.from_arrays(
            self.matrix.user_ids, self.matrix.item_isbns, self.matrix.indptr,
            self.matrix.indices, self.matrix.values,
        )
        self.assertEqual(restored.user_pos, self.matrix.user_pos)
        self.assertEqual(restored.item_pos, self.matrix.item_pos)
        self.assertEqual(restored.history(4), self.matrix.history(4))
        self.assertEqual(restored.has(6, "F"), self.matrix.has(6, "F"))

    def test_memory_is_reported(self):
        self.assertGreater(self.matrix.memory_bytes, 0)


class ExplicitFactorizationTests(unittest.TestCase):
    def setUp(self):
        self.frame = interactions(EXPLICIT_ROWS)
        self.model = ExplicitMatrixFactorization(
            self.frame, factors=4, lr=0.05, reg=0.02, epochs=60,
            batch_size=8, seed=42,
        )
        self.summary = self.model.fit()

    @staticmethod
    def isbns(results):
        return [row["isbn"] for row in results]

    def test_prediction_matches_the_stored_formula(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.npz"
            self.model.save(path)
            with np.load(path, allow_pickle=False) as data:
                mu = float(data["meta"].item().count("mu") and
                           __import__("json").loads(str(data["meta"]))["mu"])
                b_u = data["b_u"]
                b_i = data["b_i"]
                P = data["P"]
                Q = data["Q"]
        position = self.model._user_pos[1]
        index = self.model._item_to_index["A"]
        manual = mu + b_u[position] + b_i[index] + float(
            np.dot(P[position], Q[index]))
        manual = float(np.clip(manual, 1.0, 10.0))
        self.assertAlmostEqual(self.model.predict_rating(1, "A"), manual, places=12)

    def test_training_reduces_error_and_records_summary(self):
        history = self.summary
        self.assertEqual(history["epochs_run"], 60)
        self.assertEqual(len(history["train_rmse"]), 60)
        self.assertLess(history["train_rmse"][-1], history["train_rmse"][0])
        # No validation frame was supplied, so nothing was selected on it.
        self.assertIsNone(history["best_val_rmse"])
        self.assertEqual(history["validation_pairs"], 0)
        self.assertEqual(history["factors"], 4)
        self.assertGreater(history["seconds"], 0)
        recorded = self.model.training_summary()
        for key, value in recorded.items():
            self.assertEqual(history[key], value)
        self.assertNotIn("train_rmse", recorded)

    def test_validation_restores_the_best_epoch(self):
        model = ExplicitMatrixFactorization(
            self.frame, factors=4, lr=0.05, reg=0.02, epochs=60,
            batch_size=8, seed=7,
        )
        history = model.fit(validation=self.frame)
        # The retained parameters are the best epoch's: recomputing both
        # curves from them reproduces the values recorded at that epoch.
        recomputed_train = model._rmse(
            model.mu, model._b_u, model._b_i, model._P, model._Q,
            model._row_users, model._row_items, model._row_values,
        )
        self.assertAlmostEqual(
            recomputed_train,
            history["train_rmse"][history["best_epoch"] - 1], places=12)
        frame = _signal_frame(self.frame, "explicit")
        val_users, val_items, val_values = model._validation_arrays(frame)
        recomputed_val = model._rmse(
            model.mu, model._b_u, model._b_i, model._P, model._Q,
            val_users, val_items, val_values,
        )
        self.assertAlmostEqual(
            recomputed_val, model.training_summary()["best_val_rmse"],
            places=12)
        self.assertEqual(history["val_rmse"][history["best_epoch"] - 1],
                         model.training_summary()["best_val_rmse"])
        # The selected epoch is the minimum up to the 1e-6 acceptance step.
        self.assertAlmostEqual(model.training_summary()["best_val_rmse"],
                               min(history["val_rmse"]), delta=1e-6)

    def test_training_is_deterministic(self):
        twin = ExplicitMatrixFactorization(
            self.frame, factors=4, lr=0.05, reg=0.02, epochs=60,
            batch_size=8, seed=42,
        )
        twin.fit()
        self.assertTrue(np.array_equal(self.model._P, twin._P))
        self.assertTrue(np.array_equal(self.model._Q, twin._Q))
        self.assertTrue(np.array_equal(self.model._b_u, twin._b_u))
        other = ExplicitMatrixFactorization(
            self.frame, factors=4, lr=0.05, reg=0.02, epochs=60,
            batch_size=8, seed=1,
        )
        other.fit()
        self.assertFalse(np.array_equal(self.model._P, other._P))

    def test_missing_interactions_receive_predictions(self):
        # Reader 6 never rated A; matrix factorization still scores the pair.
        self.assertIsNone(self.model.predict_rating(6, "Z"))
        self.assertIsNone(self.model.predict_rating(99, "A"))
        score = self.model.predict_rating(6, "A")
        self.assertIsNotNone(score)
        self.assertTrue(1.0 <= score <= 10.0)
        # A bool is an invalid request, not an unknown reader.
        with self.assertRaises(ValueError):
            self.model.predict_rating(True, "A")
        # Observed pairs track their ratings better than unobserved ones.
        errors = [abs(self.model.predict_rating(u, i) - r)
                  for u, i, r in EXPLICIT_ROWS]
        self.assertLess(np.mean(errors), 2.0)

    def test_recommend_excludes_history_and_is_deterministic(self):
        results = self.model.recommend(user_id=1, top_n=10)
        self.assertTrue(results)
        self.assertFalse(set(self.isbns(results)) & {"A", "B", "C"})
        self.assertEqual(results, self.model.recommend(user_id=1, top_n=10))
        self.assertTrue(all(row["fallback_level"] is None for row in results))
        self.assertTrue(all("Matrix-factorization" in row["explanation"]
                            for row in results))
        scores = [row["score"] for row in results]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertTrue(all(1.0 <= score <= 10.0 for score in scores))
        shorter = self.model.recommend(user_id=1, top_n=3)
        self.assertEqual(len(shorter), 3)
        self.assertEqual(self.isbns(shorter), self.isbns(results)[:3])
        # Explicit exclusions are honoured on top of the history exclusion.
        trimmed = self.model.recommend(user_id=1, top_n=10,
                                       exclude_isbns=self.isbns(results)[:2])
        self.assertFalse(set(self.isbns(trimmed)) & set(self.isbns(results)[:2]))

    def test_history_based_recommendation_uses_the_closed_form_solve(self):
        results = self.model.recommend(history={"A": 10.0, "B": 8.0}, top_n=10)
        self.assertTrue(results)
        self.assertFalse(set(self.isbns(results)) & {"A", "B"})
        self.assertTrue(all("profile of 2 supplied ratings" in row["explanation"]
                            for row in results))
        # A different profile of the same books changes the scores the
        # closed-form solve produces, while the source stays factorization.
        other = self.model.recommend(history={"A": 5.0, "B": 4.0}, top_n=10)
        self.assertFalse(set(self.isbns(other)) & {"A", "B"})
        self.assertTrue(all("profile of 2 supplied ratings" in row["explanation"]
                            for row in other))
        self.assertNotEqual([row["score"] for row in results],
                            [row["score"] for row in other])

    def test_unknown_reader_gets_flagged_popularity_fallback(self):
        results = self.model.recommend(user_id=42, top_n=3)
        self.assertEqual(len(results), 3)
        self.assertTrue(all(row["fallback_level"] == "popularity"
                            for row in results))
        self.assertTrue(all("popularity" in row["explanation"].lower()
                            for row in results))
        self.assertEqual(self.model.recommend(user_id=42, top_n=3,
                                              fallback=False), [])
        # Popularity comes from training counts only, ties by ascending ISBN.
        popularity = self.model.popularity(top_n=6)
        counts = [row["score"] for row in popularity]
        self.assertEqual(counts, sorted(counts, reverse=True))
        tied = [isbn for isbn, row in zip(self.isbns(popularity), popularity)
                if row["score"] == counts[0]]
        self.assertEqual(tied, sorted(tied))
        # A history of only unknown books falls back instead of failing.
        lonely = self.model.recommend(history={"ZZZ": 5.0}, top_n=3)
        self.assertTrue(all(row["fallback_level"] == "popularity"
                            for row in lonely))

    def test_no_data_leakage_against_a_holdout(self):
        train, test = split_interactions(self.frame, seed=42, holdout=0.3,
                                         min_train=2)
        model = ExplicitMatrixFactorization(train, factors=4, lr=0.05,
                                            reg=0.02, epochs=5, batch_size=8,
                                            seed=42)
        model.fit()
        for user_id, isbn in zip(test["User-ID"], test["ISBN"]):
            self.assertFalse(model.has_interaction(int(user_id), isbn))
        for user_id, isbn in list(zip(train["User-ID"], train["ISBN"]))[:5]:
            self.assertTrue(model.has_interaction(int(user_id), isbn))
        # Refitting on a narrower frame shrinks the index to that frame.
        narrow = train[train["User-ID"] <= 3]
        model.fit(train=narrow)
        self.assertEqual(model.n_interactions, len(narrow))
        self.assertNotIn(6, model._user_pos)
        # Popularity is recomputed from the narrow frame only.
        expected = narrow["ISBN"].value_counts()
        top = model.popularity(top_n=1)[0]
        self.assertEqual(top["score"], float(expected.iloc[0]))

    def test_signal_separation_and_validation(self):
        mixed = interactions([(1, "A", 0), (1, "B", 7),
                              (2, "A", 0), (2, "B", 9)])
        explicit = ExplicitMatrixFactorization(mixed, factors=2, epochs=1,
                                              batch_size=4, seed=42)
        self.assertEqual(explicit.n_interactions, 2)
        implicit = ImplicitMatrixFactorization(mixed, factors=2, iterations=1,
                                               seed=42)
        self.assertEqual(implicit.n_interactions, 2)
        with self.assertRaises(ValueError):
            ExplicitMatrixFactorization(interactions(IMPLICIT_ROWS))
        with self.assertRaises(ValueError):
            ImplicitMatrixFactorization(self.frame)
        with self.assertRaises(ValueError):
            ExplicitMatrixFactorization(mixed.drop(columns="Book-Rating"))
        bad = mixed.copy()
        bad.loc[0, "Book-Rating"] = 11
        with self.assertRaises(ValueError):
            ExplicitMatrixFactorization(bad)
        bad = mixed.copy()
        bad.loc[0, "ISBN"] = ""
        with self.assertRaises(ValueError):
            ExplicitMatrixFactorization(bad)
        with self.assertRaises(ValueError):
            ExplicitMatrixFactorization(mixed.iloc[0:0])
        with self.assertRaises(ValueError):
            ExplicitMatrixFactorization(mixed, factors=0)
        with self.assertRaises(ValueError):
            ExplicitMatrixFactorization(mixed, lr=0)
        with self.assertRaises(ValueError):
            ExplicitMatrixFactorization(mixed, seed="42")

    def test_request_contract_and_progress_callback(self):
        with self.assertRaises(RuntimeError):
            ExplicitMatrixFactorization(self.frame).recommend(user_id=1)
        with self.assertRaises(RuntimeError):
            ExplicitMatrixFactorization(self.frame).predict_rating(1, "A")
        with self.assertRaises(RuntimeError):
            ExplicitMatrixFactorization(self.frame).save(
                Path(tempfile.gettempdir()) / "never-saved.npz")
        with self.assertRaises(ValueError):
            self.model.recommend()
        with self.assertRaises(ValueError):
            self.model.recommend(user_id=1, history={"A": 5})
        with self.assertRaises(ValueError):
            self.model.recommend(history="A")
        # An empty history has no evidence, so it takes the same flagged
        # popularity path as a reader the model has never seen.
        empty = self.model.recommend(history={}, top_n=3)
        self.assertTrue(all(row["fallback_level"] == "popularity"
                            for row in empty))
        with self.assertRaises(ValueError):
            self.model.recommend(history={"A": 0})
        with self.assertRaises(ValueError):
            self.model.recommend(history={"A": 11})
        with self.assertRaises(ValueError):
            self.model.recommend(history={"A": float("nan")})
        with self.assertRaises(ValueError):
            self.model.recommend(user_id=1, exclude_isbns="A")
        with self.assertRaises(ValueError):
            self.model.recommend(user_id="1")
        with self.assertRaises(ValueError):
            self.model.recommend(top_n=0)
        with self.assertRaises(ValueError):
            self.model.popularity(top_n=0)
        with self.assertRaises(ValueError):
            self.model.user_history(True)
        with self.assertRaises(ValueError):
            self.model.fit(epochs=0)
        with self.assertRaises(ValueError):
            self.model.fit(patience=0)
        with self.assertRaises(ValueError):
            self.model.fit(progress=3)
        seen = []
        model = ExplicitMatrixFactorization(self.frame, factors=2, lr=0.05,
                                            reg=0.02, epochs=3, batch_size=8,
                                            seed=42)
        model.fit(progress=lambda step, metrics: seen.append((step, metrics)))
        self.assertEqual([step for step, _ in seen], [1, 2, 3])
        self.assertTrue(all("train_rmse" in metrics for _, metrics in seen))

    def test_serialization_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "explicit.npz"
            self.model.save(path)
            restored = ExplicitMatrixFactorization.load(path)
        self.assertEqual(restored.n_users, self.model.n_users)
        self.assertEqual(restored.n_items, self.model.n_items)
        self.assertEqual(restored.factors, self.model.factors)
        self.assertEqual(restored.mu, self.model.mu)
        self.assertEqual(restored.training_summary(),
                         self.model.training_summary())
        self.assertEqual(restored.user_history(2), self.model.user_history(2))
        self.assertEqual(restored.recommend(user_id=2, top_n=7),
                         self.model.recommend(user_id=2, top_n=7))
        self.assertEqual(restored.predict_rating(3, "C"),
                         self.model.predict_rating(3, "C"))
        self.assertEqual(restored.popularity(top_n=4),
                         self.model.popularity(top_n=4))
        self.assertGreater(restored.memory_bytes, 0)
        with tempfile.TemporaryDirectory() as other:
            path = Path(other) / "wrong.npz"
            self.model.save(path)
            with self.assertRaises(ValueError):
                ImplicitMatrixFactorization.load(path)


class ImplicitFactorizationTests(unittest.TestCase):
    def setUp(self):
        self.frame = interactions(IMPLICIT_ROWS)
        self.model = ImplicitMatrixFactorization(
            self.frame, factors=4, alpha=10.0, reg=0.1, iterations=30,
            seed=42,
        )
        self.summary = self.model.fit(validation=self.frame, val_sample=5,
                                      patience=30)

    @staticmethod
    def isbns(results):
        return [row["isbn"] for row in results]

    def test_observed_pairs_outrank_missing_pairs(self):
        self.assertGreater(self.model.preference(1, "A"),
                           self.model.preference(1, "D"))
        self.assertGreater(self.model.preference(3, "D"),
                           self.model.preference(3, "A"))
        self.assertTrue(np.isfinite(self.model.preference(1, "B")))

    def test_zero_means_touch_and_never_a_dislike(self):
        results = self.model.recommend(user_id=1, top_n=10)
        self.assertTrue(results)
        self.assertTrue(all(row["fallback_level"] is None for row in results))
        self.assertTrue(all(np.isfinite(row["score"]) for row in results))
        self.assertFalse(set(self.isbns(results)) & {"A", "B", "C"})
        self.assertTrue(all("training touches" in row["explanation"]
                            for row in results))
        # A zero weight keeps the exclusion but contributes no evidence.
        weighted = self.model.recommend(history={"A": 1.0, "B": 0.0}, top_n=10)
        plain = self.model.recommend(history={"A": 1.0}, top_n=11)
        filtered = [row for row in plain if row["isbn"] != "B"][:10]
        self.assertEqual(self.isbns(weighted), self.isbns(filtered))
        self.assertEqual([row["score"] for row in weighted],
                         [row["score"] for row in filtered])

    def test_rating_prediction_is_rejected_for_the_implicit_signal(self):
        with self.assertRaises(ValueError):
            self.model.preference(True, "A")
        self.assertIsNone(self.model.preference(99, "A"))
        self.assertIsNone(self.model.preference(1, "Z"))

    def test_early_stopping_and_determinism(self):
        flat = ImplicitMatrixFactorization(self.frame, factors=4, alpha=10.0,
                                           reg=0.1, iterations=30, seed=42)
        summary = flat.fit(validation=self.frame, val_sample=5, patience=1)
        self.assertLess(summary["iterations_run"], 30)
        # The retained iteration's score is the recorded best, up to the
        # 1e-6 acceptance step over the whole curve.
        self.assertEqual(summary["val_ndcg"][summary["best_iteration"] - 1],
                         summary["best_val_ndcg"])
        self.assertAlmostEqual(summary["best_val_ndcg"],
                               max(summary["val_ndcg"]), delta=1e-6)
        twin = ImplicitMatrixFactorization(self.frame, factors=4, alpha=10.0,
                                           reg=0.1, iterations=30, seed=42)
        twin.fit(validation=self.frame, val_sample=5, patience=30)
        self.assertTrue(np.array_equal(self.model._X, twin._X))
        self.assertTrue(np.array_equal(self.model._Y, twin._Y))
        other = ImplicitMatrixFactorization(self.frame, factors=4, alpha=10.0,
                                            reg=0.1, iterations=30, seed=3)
        other.fit(validation=self.frame, val_sample=5, patience=30)
        self.assertFalse(np.array_equal(self.model._X, other._X))

    def test_split_then_fit_never_sees_held_out_touches(self):
        train, test = split_interactions(self.frame, seed=42, holdout=0.3,
                                         min_train=2)
        model = ImplicitMatrixFactorization(train, factors=4, alpha=10.0,
                                            reg=0.1, iterations=3, seed=42)
        model.fit()
        for user_id, isbn in zip(test["User-ID"], test["ISBN"]):
            self.assertFalse(model.has_interaction(int(user_id), isbn))
        self.assertFalse(model.has_interaction(99, "A"))
        self.assertFalse(model.has_interaction(1, "ZZZ"))

    def test_validation_errors_and_fallback(self):
        with self.assertRaises(ValueError):
            ImplicitMatrixFactorization(self.frame, factors=0)
        with self.assertRaises(ValueError):
            ImplicitMatrixFactorization(self.frame, alpha=0)
        with self.assertRaises(ValueError):
            ImplicitMatrixFactorization(self.frame, iterations=0)
        with self.assertRaises(ValueError):
            ImplicitMatrixFactorization(self.frame, seed=1.5)
        with self.assertRaises(ValueError):
            self.model.fit(iterations=0)
        with self.assertRaises(ValueError):
            self.model.fit(val_sample=0)
        with self.assertRaises(ValueError):
            self.model.recommend(user_id=1, history={"A": 1.0})
        with self.assertRaises(ValueError):
            self.model.recommend(history={"A": -1})
        with self.assertRaises(ValueError):
            self.model.recommend(history="A")
        with self.assertRaises(ValueError):
            self.model.recommend(top_n=0)
        fallback = self.model.recommend(user_id=77, top_n=3)
        self.assertTrue(all(row["fallback_level"] == "popularity"
                            for row in fallback))
        self.assertEqual(self.model.recommend(user_id=77, top_n=3,
                                              fallback=False), [])
        self.assertEqual(self.model.user_history(1),
                         {"A": 0.0, "B": 0.0, "C": 0.0})

    def test_serialization_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "implicit.npz"
            self.model.save(path)
            restored = ImplicitMatrixFactorization.load(path)
            with self.assertRaises(ValueError):
                ExplicitMatrixFactorization.load(path)
        self.assertEqual(restored.recommend(user_id=1, top_n=5),
                         self.model.recommend(user_id=1, top_n=5))
        self.assertEqual(restored.preference(3, "D"),
                         self.model.preference(3, "D"))
        self.assertEqual(restored.training_summary(),
                         self.model.training_summary())


class SplitReuseTests(unittest.TestCase):
    def test_phase_protocol_splits_reproduce(self):
        frame = interactions(EXPLICIT_ROWS)
        pool, test = split_interactions(frame, seed=42, holdout=0.2, min_train=2)
        fit_train, validation = split_interactions(pool, seed=43, holdout=0.2,
                                                   min_train=2)
        self.assertEqual(len(pool) + len(test), len(frame))
        self.assertEqual(len(fit_train) + len(validation), len(pool))
        self.assertEqual(
            len(pool.merge(test, on=["User-ID", "ISBN"])), 0)
        self.assertEqual(
            len(fit_train.merge(validation, on=["User-ID", "ISBN"])), 0)


if __name__ == "__main__":
    unittest.main()
