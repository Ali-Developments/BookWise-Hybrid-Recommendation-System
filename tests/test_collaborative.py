"""Check item-based collaborative filtering, signal separation, and the split."""

import unittest

import numpy as np
import pandas as pd

from src.recommenders.collaborative import CollaborativeRecommender, split_interactions


def interactions(rows):
    return pd.DataFrame(rows, columns=["User-ID", "ISBN", "Book-Rating"])


class SplitTests(unittest.TestCase):
    def setUp(self):
        # Two power users, two tiny users, one mid-size user.
        self.frame = interactions(
            [(1, isbn, 5) for isbn in ("A", "B", "C", "D", "E", "F")]
            + [(2, isbn, 5) for isbn in ("A", "B", "C", "D", "E")]
            + [(3, "A", 5), (3, "B", 5), (3, "C", 5)]
            + [(4, "A", 5)]
            + [(5, "A", 5), (5, "B", 5)]
        )

    def test_split_is_disjoint_preserving_and_deterministic(self):
        train, test = split_interactions(self.frame, seed=42, holdout=0.2, min_train=2)
        train_pairs = set(zip(train["User-ID"], train["ISBN"]))
        test_pairs = set(zip(test["User-ID"], test["ISBN"]))
        self.assertEqual(len(train_pairs & test_pairs), 0)
        self.assertEqual(len(train) + len(test), len(self.frame))
        train2, test2 = split_interactions(self.frame, seed=42, holdout=0.2, min_train=2)
        self.assertTrue(train.equals(train2))
        self.assertTrue(test.equals(test2))

    def test_split_respects_min_train_and_small_users(self):
        train, test = split_interactions(self.frame, seed=42, holdout=0.5, min_train=2)
        # Every reader who contributed a test row keeps at least min_train
        # training rows; readers with too few rows stay entirely in training.
        test_users = set(test["User-ID"])
        sizes = train[train["User-ID"].isin(test_users)].groupby("User-ID").size()
        self.assertTrue(len(sizes) > 0)
        self.assertGreaterEqual(sizes.min(), 2)
        self.assertNotIn(4, test_users)
        self.assertNotIn(5, test_users)
        self.assertEqual(test_users, {1, 2, 3})

    def test_split_rejects_invalid_arguments(self):
        with self.assertRaises(ValueError):
            split_interactions(self.frame.drop(columns="ISBN"))
        with self.assertRaises(ValueError):
            split_interactions(self.frame, seed="42")
        with self.assertRaises(ValueError):
            split_interactions(self.frame, holdout=0)
        with self.assertRaises(ValueError):
            split_interactions(self.frame, holdout=1.5)
        with self.assertRaises(ValueError):
            split_interactions(self.frame, min_train=0)
        with self.assertRaises(ValueError):
            split_interactions(self.frame.iloc[0:0])


class ExplicitTests(unittest.TestCase):
    """Adjusted-cosine model over a hand-checkable fixture."""

    def setUp(self):
        self.frame = interactions([
            (1, "A", 10), (1, "B", 8),
            (2, "A", 6), (2, "B", 9),
            (3, "A", 8), (3, "B", 7),
            (4, "C", 5), (4, "D", 4),
            (5, "C", 7), (5, "D", 6),
            (6, "A", 5), (6, "C", 5),
        ])
        self.model = CollaborativeRecommender(
            self.frame, signal="explicit", min_item_support=2, min_pair_count=1,
        )

    @staticmethod
    def isbns(results):
        return [row["isbn"] for row in results]

    def test_adjusted_cosine_matches_hand_computation(self):
        # m_A = (10+6+8+5)/4 = 7.25; m_B = (8+9+7)/3 = 8
        # shared readers 1..3: devA = 2.75, -1.25, 0.75 ; devB = 0, 1, -1
        # xy = -2 ; xx = 9.6875 ; yy = 2
        expected = -2.0 / np.sqrt(9.6875 * 2.0)
        results = {row["isbn"]: row for row in self.model.similar_items("A", top_n=10)}
        self.assertIn("B", results)
        self.assertAlmostEqual(results["B"]["similarity"], expected, places=6)
        self.assertIn("Adjusted-cosine", results["B"]["explanation"])
        self.assertIn("shared training readers", results["B"]["explanation"])
        # Items without a shared reader never become neighbours.
        self.assertNotIn("D", results)

    def test_similar_items_is_ranked_deterministic_and_validated(self):
        results = self.model.similar_items("A", top_n=10)
        scores = [row["similarity"] for row in results]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(results, self.model.similar_items("A", top_n=10))
        with self.assertRaises(ValueError):
            self.model.similar_items("ZZZ")
        with self.assertRaises(ValueError):
            self.model.similar_items("A", top_n=0)
        with self.assertRaises(ValueError):
            self.model.similar_items("")
        # Unsupported-but-known item has no neighbours instead of raising.
        sparse = CollaborativeRecommender(
            self.frame, signal="explicit", min_item_support=99, min_pair_count=1,
        )
        self.assertEqual(sparse.similar_items("A"), [])
        self.assertEqual(sparse.recommend(user_id=1, top_n=5),
                         sparse.popularity(top_n=5, exclude_isbns=("A", "B")))

    def test_min_pair_count_and_min_item_support_filter_pairs(self):
        strict = CollaborativeRecommender(
            self.frame, signal="explicit", min_item_support=2, min_pair_count=2,
        )
        # A-C co-occurs in one reader only, so it disappears.
        self.assertEqual(self.isbns(strict.similar_items("A", top_n=10)), ["B"])
        # min_item_support=3 drops D (two interactions) from the index.
        picky = CollaborativeRecommender(
            self.frame, signal="explicit", min_item_support=3, min_pair_count=1,
        )
        self.assertEqual(picky.supported_count, 3)
        self.assertEqual(picky.similar_items("D"), [])
        self.assertIn("D", picky.items)
        # A and C still share one reader, which min_pair_count=1 keeps.
        self.assertEqual(self.isbns(picky.similar_items("C", top_n=10)), ["A"])

    def test_recommend_excludes_history_and_is_deterministic(self):
        results = self.model.recommend(user_id=1, top_n=10)
        self.assertFalse(set(self.isbns(results)) & {"A", "B"})
        self.assertTrue(results)
        self.assertEqual(results, self.model.recommend(user_id=1, top_n=10))
        self.assertTrue(all(row["fallback_level"] is None for row in results))
        self.assertTrue(all(1.0 <= row["score"] <= 10.0 for row in results))
        self.assertIn("Predicted rating", results[0]["explanation"])
        # Reader 6's history is A and C; D remains reachable through pairs.
        self.assertFalse(set(self.isbns(self.model.recommend(user_id=6))) & {"A", "C"})

    def test_recommend_requires_exactly_one_source(self):
        with self.assertRaises(ValueError):
            self.model.recommend()
        with self.assertRaises(ValueError):
            self.model.recommend(user_id=1, history={"C": 5})
        with self.assertRaises(ValueError):
            self.model.recommend(history="A")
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

    def test_unknown_reader_gets_flagged_popularity_fallback(self):
        results = self.model.recommend(user_id=999, top_n=3)
        self.assertEqual(len(results), 3)
        self.assertTrue(all(row["fallback_level"] == "popularity" for row in results))
        self.assertTrue(all("popularity" in row["explanation"].lower()
                            for row in results))
        self.assertEqual(self.model.recommend(user_id=999, top_n=3, fallback=False), [])
        # A history with no supported item also falls back instead of failing.
        lonely = interactions([(7, "Z", 5), (7, "Y", 5)])
        model = CollaborativeRecommender(
            pd.concat([self.frame, lonely], ignore_index=True),
            signal="explicit", min_item_support=2, min_pair_count=1,
        )
        results = model.recommend(user_id=7, top_n=3)
        self.assertTrue(all(row["fallback_level"] == "popularity" for row in results))

    def test_history_values_scale_the_explicit_profile(self):
        base = self.model.recommend(history={"A": 10, "B": 8}, top_n=10)
        scaled = self.model.recommend(history={"A": 5, "B": 4}, top_n=10)
        # Halving every rating halves the reader mean and every deviation, so
        # each prediction is exactly halved and the ranking is unchanged.
        self.assertEqual(self.isbns(base), self.isbns(scaled))
        for original, halved in zip(base, scaled):
            self.assertAlmostEqual(halved["score"], original["score"] / 2, places=5)

    def test_predict_rating_is_bounded_and_returns_none_when_impossible(self):
        # Reader 4 history C=5, D=4 (mean 4.5); C is A's only neighbour with
        # similarity 1.0 -> 4.5 + 1.0*(5-4.5) = 5.0.
        prediction = self.model.predict_rating(4, "A")
        self.assertIsNotNone(prediction)
        self.assertAlmostEqual(prediction, 5.0, places=6)
        self.assertIsNone(self.model.predict_rating(999, "A"))
        self.assertIsNone(self.model.predict_rating(1, "ZZZ"))
        # Reader 1 shares no neighbour with D, so no prediction is invented.
        self.assertIsNone(self.model.predict_rating(1, "D"))
        with self.assertRaises(ValueError):
            self.model.predict_rating("1", "A")
        with self.assertRaises(ValueError):
            self.model.predict_rating(1, "")

    def test_signal_separation_and_validation(self):
        mixed = interactions([(1, "A", 0), (1, "B", 7), (2, "A", 0), (2, "B", 9)])
        explicit = CollaborativeRecommender(
            mixed, signal="explicit", min_item_support=1, min_pair_count=1,
        )
        implicit = CollaborativeRecommender(
            mixed, signal="implicit", min_item_support=1, min_pair_count=1,
        )
        self.assertEqual(explicit.n_interactions, 2)
        self.assertEqual(implicit.n_interactions, 2)
        self.assertEqual(set(explicit.items), {"B"})
        self.assertEqual(set(implicit.items), {"A"})
        with self.assertRaises(ValueError):
            CollaborativeRecommender(mixed, signal="hybrid")
        with self.assertRaises(ValueError):
            CollaborativeRecommender(mixed.drop(columns="Book-Rating"))
        bad = mixed.copy()
        bad.loc[0, "Book-Rating"] = 11
        with self.assertRaises(ValueError):
            CollaborativeRecommender(bad)
        bad = mixed.copy()
        bad["User-ID"] = bad["User-ID"].astype(float)
        with self.assertRaises(ValueError):
            CollaborativeRecommender(bad)
        bad = mixed.copy()
        bad.loc[0, "ISBN"] = ""
        with self.assertRaises(ValueError):
            CollaborativeRecommender(bad)
        bad = mixed.copy()
        bad.loc[0, "ISBN"] = None
        with self.assertRaises(ValueError):
            CollaborativeRecommender(bad)
        only_implicit = interactions([(1, "A", 0), (2, "A", 0)])
        with self.assertRaises(ValueError):
            CollaborativeRecommender(only_implicit, signal="explicit")
        with self.assertRaises(ValueError):
            CollaborativeRecommender(mixed.iloc[0:0])


class ImplicitTests(unittest.TestCase):
    """Binary-cosine model: a stored zero is a touch, never a dislike."""

    def setUp(self):
        self.frame = interactions([
            (1, "A", 0), (1, "B", 0), (1, "C", 0),
            (2, "A", 0), (2, "B", 0),
            (3, "A", 0), (3, "B", 0), (3, "D", 0),
            (4, "C", 0), (4, "D", 0),
        ])
        self.model = CollaborativeRecommender(
            self.frame, signal="implicit", min_item_support=2, min_pair_count=1,
        )

    @staticmethod
    def isbns(results):
        return [row["isbn"] for row in results]

    def test_binary_cosine_matches_hand_computation(self):
        results = {row["isbn"]: row for row in self.model.similar_items("A", top_n=10)}
        # count(A,B)=3, support 3 and 3 -> 3/sqrt(9) = 1.0
        self.assertAlmostEqual(results["B"]["similarity"], 1.0, places=6)
        # count(A,D)=1, support 3 and 2 -> 1/sqrt(6)
        self.assertAlmostEqual(results["D"]["similarity"], 1 / np.sqrt(6), places=6)
        self.assertIn("Binary-cosine", results["B"]["explanation"])
        self.assertTrue(all(row["similarity"] >= 0 for row in results.values()))

    def test_rating_prediction_is_rejected_for_implicit_signal(self):
        with self.assertRaises(ValueError):
            self.model.predict_rating(1, "A")

    def test_zero_valued_history_produces_collaborative_results(self):
        # The stored 0 means "touched": reader 1 must get collaborative
        # results, not a fallback, and no score may be negative.
        results = self.model.recommend(user_id=1, top_n=10)
        self.assertTrue(results)
        self.assertTrue(all(row["fallback_level"] is None for row in results))
        self.assertTrue(all(row["score"] >= 0 for row in results))
        self.assertFalse(set(self.isbns(results)) & {"A", "B", "C"})
        self.assertIn("Co-interaction score", results[0]["explanation"])
        # Explicit ratings are not accepted by the implicit model.
        with self.assertRaises(ValueError):
            self.model.recommend(history={"A": -1})
        with self.assertRaises(ValueError):
            self.model.recommend(user_id=1, history="A")

    def test_zero_weight_entry_is_excluded_but_scores_nothing(self):
        weighted = self.model.recommend(history={"A": 1.0, "B": 0.0}, top_n=10)
        plain = self.model.recommend(history={"A": 1.0}, top_n=10)
        self.assertNotIn("B", self.isbns(weighted))
        # Removing B from the candidate pool must not rescore anything.
        self.assertEqual(self.isbns(weighted),
                         [isbn for isbn in self.isbns(plain) if isbn != "B"])
        self.assertEqual([row["score"] for row in weighted],
                         [row["score"] for row in plain if row["isbn"] != "B"])

    def test_unknown_reader_falls_back_and_validation_holds(self):
        results = self.model.recommend(user_id=42, top_n=3)
        self.assertTrue(all(row["fallback_level"] == "popularity" for row in results))
        with self.assertRaises(ValueError):
            self.model.recommend(user_id=1, history={"B": 1.0})
        with self.assertRaises(ValueError):
            self.model.recommend(history="A")
        with self.assertRaises(ValueError):
            self.model.similar_items("ZZZ")

    def test_split_then_fit_never_sees_held_out_pairs(self):
        train, test = split_interactions(self.frame, seed=42, holdout=0.3, min_train=2)
        model = CollaborativeRecommender(
            train, signal="implicit", min_item_support=1, min_pair_count=1,
        )
        held_out = list(zip(test["User-ID"], test["ISBN"]))
        self.assertTrue(held_out)
        for user_id, isbn in held_out:
            self.assertFalse(model.has_interaction(int(user_id), isbn))
        # Training pairs remain visible.
        for user_id, isbn in list(zip(train["User-ID"], train["ISBN"]))[:5]:
            self.assertTrue(model.has_interaction(int(user_id), isbn))
        self.assertFalse(model.has_interaction(999, "A"))
        self.assertFalse(model.has_interaction(1, "ZZZ"))


class ReportingTests(unittest.TestCase):
    def test_summary_and_memory_are_reportable(self):
        frame = interactions([
            (1, "A", 10), (1, "B", 8),
            (2, "A", 6), (2, "B", 9),
            (3, "A", 8), (3, "B", 7),
        ])
        model = CollaborativeRecommender(
            frame, signal="explicit", min_item_support=2, min_pair_count=1,
        )
        summary = model.pair_summary()
        self.assertEqual(summary["pairs"], model.n_pairs)
        self.assertGreaterEqual(summary["mean_similarity"], -1.0)
        self.assertLessEqual(summary["max_similarity"], 1.0)
        self.assertGreaterEqual(summary["share_negative"], 0.0)
        self.assertGreater(model.memory_bytes, 0)
        self.assertEqual(model.items, ("A", "B"))
        self.assertEqual(model.n_users, 3)
        self.assertEqual(model.n_interactions, 6)
        empty = CollaborativeRecommender(
            frame, signal="explicit", min_item_support=99, min_pair_count=1,
        )
        self.assertEqual(empty.pair_summary(), {"pairs": 0})
        history = model.user_history(1)
        self.assertEqual(history, {"A": 10.0, "B": 8.0})
        with self.assertRaises(ValueError):
            model.user_history(99)
        with self.assertRaises(ValueError):
            model.user_history(True)
        popularity = model.popularity(top_n=2)
        self.assertEqual([row["isbn"] for row in popularity], ["A", "B"])
        self.assertEqual(popularity[0]["score"], 3.0)
        self.assertEqual(
            [row["isbn"] for row in model.popularity(top_n=2, exclude_isbns=("A",))],
            ["B"],
        )
        with self.assertRaises(ValueError):
            model.popularity(top_n=0)


if __name__ == "__main__":
    unittest.main()
