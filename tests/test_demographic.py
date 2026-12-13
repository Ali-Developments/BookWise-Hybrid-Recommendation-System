"""Behavioral tests for demographic ranking, fallbacks, and held-out evaluation."""

import unittest

import pandas as pd

from src.recommenders.demographic import (
    DemographicConfig, DemographicRecommender, evaluate, location_key, split_users,
)


class DemographicTests(unittest.TestCase):
    def setUp(self):
        self.london = "london, england, united kingdom"
        self.toronto = "toronto, ontario, canada"
        self.books = pd.DataFrame({
            "ISBN": ["0001", "0002", "0003", "0004"],
            "Book-Title": ["One", "Two", "Three", "Four"],
            "Book-Author": [None, "B", "C", "D"],
            "Publisher": [None, "Press", None, None],
            "Publication-Year-Clean": [2000, None, 2001, None],
        })
        self.users = pd.DataFrame([
            ("a", 22, self.london), ("b", 21, self.london),
            ("c", 22, self.toronto), ("d", 57, self.toronto),
            ("e", 56, "rare, place, country"), ("f", None, None),
        ], columns=["User-ID", "Age-Clean", "Location"])
        self.ratings = pd.DataFrame([
            ("a", "0001", 10), ("b", "0001", 10), ("a", "0002", 0),
            ("c", "0002", 9), ("d", "0002", 8), ("d", "0003", 6),
            ("e", "0003", 7), ("e", "outside", 10), ("f", "0004", 8),
        ], columns=["User-ID", "ISBN", "Book-Rating"])
        self.config = DemographicConfig(min_cohort_users=2, min_cohort_ratings=2,
                                        min_book_ratings=1, prior_strength=2)
        self.model = DemographicRecommender(self.books, self.users, self.ratings, self.config)

    def test_age_boundaries_and_configuration(self):
        for age, expected in ((5, "5-17"), (17, "5-17"), (18, "18-24"), (24, "18-24"),
                              (25, "25-34"), (65, "65-100"), (100, "65-100")):
            self.assertEqual(self.config.age_group(age), expected)
        custom = DemographicConfig(age_bands=((5, 39), (40, 100)))
        self.assertEqual(custom.age_group(39), "5-39")
        with self.assertRaises(ValueError):
            DemographicConfig(age_bands=((6, 100),))

    def test_location_key(self):
        self.assertEqual(location_key(" London , England , UNITED KINGDOM "), self.london)
        for value in (None, pd.NA, "London", "London,,UK", "London, null, UK", "London,A,B,C"):
            self.assertIsNone(location_key(value))

    def test_combined_for_unseen_user_and_shrinkage(self):
        result = self.model.recommend(user_id="unseen", age=22, location=self.london)
        self.assertEqual(result[0]["fallback_level"], "age_location")
        self.assertEqual(result[0]["isbn"], "0001")
        self.assertEqual(result[0]["supporting_ratings"], 2)
        self.assertAlmostEqual(result[0]["score"], (20 + 2 * self.model.global_mean) / 4)
        self.assertIsNone(result[0]["author"])

    def test_age_only_and_small_combined_cohort(self):
        self.assertEqual(self.model.rank(age=22)[0], "age")
        self.assertEqual(self.model.rank(age=22, location=self.toronto)[0], "age")

    def test_location_only_and_invalid_age(self):
        for age in (None, 4, 101, -8, 20.5, "unknown", float("inf"), True):
            self.assertEqual(self.model.rank(age=age, location=self.toronto)[0], "location")

    def test_missing_demographics_and_global(self):
        self.assertEqual(self.model.rank()[0], "global")
        self.assertEqual(self.model.rank(age=40, location="Null, unknown, country")[0], "global")
        self.assertEqual(self.model.rank(age=22, location=pd.NA)[0], "age")

    def test_existing_user_excludes_explicit_and_implicit_history(self):
        history = {"0001", "0002"}
        recommendations = self.model.recommend(user_id="a")
        self.assertTrue(recommendations)
        self.assertTrue(history.isdisjoint(book["isbn"] for book in recommendations))
        self.assertEqual(self.model.recommend(user_id="a", exclude_seen=False)[0]["isbn"], "0001")

    def test_catalog_only_unique_and_deterministic_top_n(self):
        result = self.model.recommend(top_n=2)
        self.assertEqual(len(result), 2)
        keys = [book["isbn"] for book in self.model.recommend(top_n=99)]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(set(keys).issubset(self.books["ISBN"]))
        self.assertEqual(result, self.model.recommend(top_n=2))
        with self.assertRaises(ValueError):
            self.model.recommend(top_n=0)

    def test_implicit_and_unmatched_do_not_affect_prior(self):
        self.assertEqual(self.model.training_rating_count, 7)
        self.assertAlmostEqual(self.model.global_mean, (10 + 10 + 9 + 8 + 6 + 7 + 8) / 7)

    def test_insufficient_item_support_and_empty_ratings(self):
        strict = DemographicConfig(min_cohort_users=3, min_cohort_ratings=4, min_book_ratings=3)
        model = DemographicRecommender(self.books, self.users, self.ratings, strict)
        self.assertEqual(model.rank(age=22, location=self.london), ("none", None, []))
        model = DemographicRecommender(self.books, self.users, self.ratings.iloc[:0], self.config)
        self.assertEqual(model.recommend(), [])

    def test_invalid_catalog_identifier(self):
        for value in (None, "", "  ", 123):
            books = self.books.copy()
            books.loc[0, "ISBN"] = value
            with self.assertRaises(ValueError):
                DemographicRecommender(books, self.users, self.ratings, self.config)

    def test_disjoint_split_and_held_out_prior(self):
        train_ids, test_ids = split_users(self.users, seed=14)
        self.assertEqual((train_ids, test_ids), split_users(self.users, seed=14))
        self.assertFalse(train_ids & test_ids)
        train_users = self.users.loc[self.users["User-ID"].isin(train_ids)]
        test_users = self.users.loc[self.users["User-ID"].isin(test_ids)]
        # The estimator must exclude held-out interactions even if a caller passes the full frame.
        model = DemographicRecommender(self.books, train_users, self.ratings, self.config)
        expected = self.ratings.loc[self.ratings["User-ID"].isin(train_ids)
                                    & self.ratings["ISBN"].isin(self.books["ISBN"])
                                    & self.ratings["Book-Rating"].gt(0), "Book-Rating"]
        self.assertEqual(model.global_mean, expected.mean())
        report = evaluate(model, self.books, test_users, self.ratings)
        self.assertEqual(report["test_users"], len(test_ids))
        self.assertEqual(sum(report["fallback_counts"].values()), report["eligible_users"])
        with self.assertRaises(ValueError):
            evaluate(model, self.books, train_users, self.ratings)

    def test_ranking_metrics_with_known_hits(self):
        test_user = pd.DataFrame([("held", 22, self.london)], columns=self.users.columns)
        held = pd.DataFrame([("held", "0001", 8), ("held", "0003", 7), ("held", "0004", 6)],
                            columns=self.ratings.columns)
        metrics = evaluate(self.model, self.books, test_user, held, k=2)
        self.assertEqual(metrics["precision"], 0.5)
        self.assertEqual(metrics["recall"], 0.5)
        self.assertAlmostEqual(metrics["ndcg"], 1 / (1 + 1 / 1.584962500721156))
        self.assertEqual(metrics["fallback_counts"], {"age_location": 1})


if __name__ == "__main__":
    unittest.main()
