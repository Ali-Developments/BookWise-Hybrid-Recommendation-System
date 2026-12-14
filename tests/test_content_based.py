"""Check TF-IDF content features, cosine ranking, and deterministic output."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch

import pandas as pd

from src.recommenders.content_based import ContentBasedRecommender


class ContentBasedTests(unittest.TestCase):
    def setUp(self):
        self.books = pd.DataFrame([
            ("0001", "The Mystery of the Old House", "Ada Gray", "Press A", 1990, False),
            ("0002", "Mystery at Sea", "Ada Gray", "Press B", 1991, False),
            ("0003", "The Mystery of the New House", "Bob Shaw", "Press A", 2000, False),
            ("0004", "Cooking Fresh", "Cara Lee", "Press C", 1992, False),
            ("0005", "Garden Cooking", None, "Press C", None, False),
            ("0006", "Garden Mystery", "Ada Gray", "Press A", 2001, False),
            ("0007", "Mystery Suspect", "Ada Gray", "Press A", 1993, True),
            ("0008", "Qxwzv Jkmpq", "Zed Zee", "Zyxwvium", 1806, False),
        ], columns=ContentBasedRecommender.SCHEMA).astype(ContentBasedRecommender.SCHEMA)
        self.model = ContentBasedRecommender(self.books)
        self.catalog = set(self.books["ISBN"])

    @staticmethod
    def isbns(results):
        return [row["isbn"] for row in results]

    def test_concurrent_seed_and_history_share_only_fitted_state(self):
        def query_a():
            return self.model.similar_books("0001", top_n=3, exclude_isbns=("0006",))

        def query_b():
            return self.model.recommend_for_history({"0004": 9}, top_n=3,
                                                    exclude_isbns=("0002",))

        expected_a, expected_b = query_a(), query_b()
        self.assertTrue(expected_a and expected_b)
        self.assertNotEqual(self.isbns(expected_a), self.isbns(expected_b))
        score_row = self.model._score_row
        with ThreadPoolExecutor(max_workers=2) as pool:
            for _ in range(3):
                first_scored, release_first = Event(), Event()

                def pause_after_score(*args):
                    scores = score_row(*args)
                    first_scored.set()
                    if not release_first.wait(5):
                        raise TimeoutError("The peer query did not complete.")
                    return scores

                with patch.object(self.model, "_score_row", side_effect=pause_after_score):
                    first = pool.submit(query_a)
                    try:
                        self.assertTrue(first_scored.wait(5))
                        second = pool.submit(query_b).result(timeout=5)
                    finally:
                        release_first.set()
                    self.assertEqual(first.result(timeout=5), expected_a)
                    self.assertEqual(second, expected_b)
        self.assertTrue({"0001", "0006"}.isdisjoint(self.isbns(expected_a)))
        self.assertTrue({"0004", "0002"}.isdisjoint(self.isbns(expected_b)))

    def test_concurrent_history_profiles_do_not_share_query_vectors(self):
        def query_a():
            return self.model.recommend_for_history({"0001": 9}, top_n=2)

        def query_b():
            return self.model.recommend_for_history({"0004": 9}, top_n=2)

        expected_a, expected_b = query_a(), query_b()
        self.assertTrue(expected_a and expected_b)
        self.assertNotEqual(self.isbns(expected_a), self.isbns(expected_b))
        first_profile_ready, release_first = Event(), Event()
        score_profile = self.model._score_profile

        def pause_first_profile(*args):
            if not first_profile_ready.is_set():
                first_profile_ready.set()
                if not release_first.wait(5):
                    raise TimeoutError("The peer profile did not complete.")
            return score_profile(*args)

        with patch.object(self.model, "_score_profile", side_effect=pause_first_profile):
            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(query_a)
                try:
                    self.assertTrue(first_profile_ready.wait(5))
                    second = pool.submit(query_b).result(timeout=5)
                finally:
                    release_first.set()
                self.assertEqual(first.result(timeout=5), expected_a)
                self.assertEqual(second, expected_b)
        self.assertNotIn("0001", self.isbns(expected_a))
        self.assertNotIn("0004", self.isbns(expected_b))

    def test_known_similar_books_rank_by_shared_signals(self):
        results = self.model.similar_books("0001", top_n=10)
        self.assertEqual(self.isbns(results), ["0002", "0003", "0006", "0004", "0005"])
        scores = [row["similarity"] for row in results]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertGreater(results[0]["similarity"], results[-1]["similarity"])
        self.assertIn("author", results[0]["explanation"])
        self.assertIn("Similarity", results[0]["explanation"])

    def test_missing_metadata_books_remain_recommenable(self):
        results = self.model.similar_books("0004", top_n=10)
        self.assertEqual(self.isbns(results)[0], "0005")
        row = results[0]
        self.assertIsNone(row["author"])
        self.assertIsNone(row["publication_year"])
        self.assertEqual(row["title"], "Garden Cooking")

    def test_unknown_and_invalid_identifiers_raise(self):
        for bad in ("ZZZZZZZZZZ", "", None, 123):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.model.similar_books(bad)

    def test_empty_feature_vector_and_suspect_rows_return_empty(self):
        self.assertFalse(self.model.is_indexable("0008"))
        self.assertEqual(self.model.similar_books("0008"), [])
        self.assertFalse(self.model.is_indexable("0007"))
        self.assertEqual(self.model.similar_books("0007"), [])
        self.assertEqual(self.model.feature_terms("0008"), [])

    def test_duplicate_identifiers_are_rejected(self):
        duplicated = pd.concat([self.books, self.books.iloc[[0]]], ignore_index=True)
        with self.assertRaises(ValueError):
            ContentBasedRecommender(duplicated)

    def test_duplicate_titles_stay_distinct_and_unique(self):
        extra = pd.DataFrame(
            [("0009", "Cooking Fresh", "Cara Lee", "Press C", 1992, False)],
            columns=ContentBasedRecommender.SCHEMA,
        ).astype(ContentBasedRecommender.SCHEMA)
        model = ContentBasedRecommender(pd.concat([self.books, extra], ignore_index=True))
        results = model.similar_books("0004", top_n=10)
        found = self.isbns(results)
        self.assertIn("0009", found)
        self.assertEqual(len(found), len(set(found)))

    def test_history_exclusion_and_top_n(self):
        results = self.model.recommend_for_history(["0001", "0006"], top_n=2)
        found = self.isbns(results)
        self.assertEqual(found, ["0002", "0003"])
        self.assertNotIn("0001", found)
        self.assertNotIn("0006", found)
        filtered = self.model.recommend_for_history(
            ["0001"], top_n=10, exclude_isbns=("0002", "0003"),
        )
        self.assertEqual(set(self.isbns(filtered)), {"0004", "0005", "0006"})

    def test_top_n_and_exclude_validation(self):
        for bad in (0, -1, 2.5, "3", None):
            with self.subTest(top_n=bad), self.assertRaises(ValueError):
                self.model.similar_books("0001", top_n=bad)
        with self.assertRaises(ValueError):
            self.model.similar_books("0001", exclude_isbns="0002")
        with self.assertRaises(ValueError):
            self.model.recommend_for_history(["0001"], top_n=0)

    def test_deterministic_ordering(self):
        first = self.model.similar_books("0001", top_n=10)
        self.assertEqual(first, self.model.similar_books("0001", top_n=10))
        history = ["0001", "0002"]
        self.assertEqual(
            self.model.recommend_for_history(history, top_n=5),
            self.model.recommend_for_history(history, top_n=5),
        )
        self.assertEqual(self.model.cold_start((), top_n=10),
                         self.model.cold_start((), top_n=10))

    def test_profile_weights_are_honored(self):
        base = {"0001": 1.0, "0006": 1.0}
        scaled = {"0006": 8.0, "0001": 8.0}
        self.assertEqual(
            self.model.recommend_for_history(base, top_n=10),
            self.model.recommend_for_history(scaled, top_n=10),
        )
        zeroed = {"0001": 1.0, "0006": 0.0}
        self.assertEqual(
            self.model.recommend_for_history(zeroed, top_n=10),
            self.model.recommend_for_history(
                {"0001": 1.0}, top_n=10, exclude_isbns=("0006",),
            ),
        )

    def test_invalid_history_inputs_raise(self):
        with self.assertRaises(ValueError):
            self.model.recommend_for_history("0001")
        with self.assertRaises(ValueError):
            self.model.recommend_for_history([123])
        with self.assertRaises(ValueError):
            self.model.recommend_for_history({"0001": -1.0})
        with self.assertRaises(ValueError):
            self.model.recommend_for_history({"0001": float("nan")})

    def test_unusable_histories_return_empty_results(self):
        self.assertEqual(self.model.recommend_for_history([], top_n=5), [])
        self.assertEqual(self.model.recommend_for_history(["ZZZZZZZZZZ"], top_n=5), [])
        self.assertEqual(self.model.recommend_for_history(["0007", "0008"], top_n=5), [])
        self.assertEqual(
            self.model.recommend_for_history({"0001": 0.0, "0006": 0.0}, top_n=5), []
        )

    def test_cold_start_returns_unrated_metadata_complete_books(self):
        cold = self.model.cold_start(("0001", "0002", "0004", "0006"), top_n=10)
        self.assertEqual(self.isbns(cold), ["0003"])
        self.assertEqual(cold[0]["similarity"], 0.0)
        self.assertIn("No recorded interactions", cold[0]["explanation"])
        full = self.model.cold_start((), top_n=10)
        self.assertEqual(self.isbns(full), ["0006", "0001", "0003", "0002", "0004"])
        with self.assertRaises(ValueError):
            self.model.cold_start("0001", top_n=5)

    def test_catalog_identifier_integrity(self):
        for query in ("0001", "0002", "0003", "0004", "0005", "0006"):
            for row in self.model.similar_books(query, top_n=10):
                self.assertIn(row["isbn"], self.catalog)
        for row in self.model.recommend_for_history(["0001"], top_n=10):
            self.assertIn(row["isbn"], self.catalog)
        for row in self.model.cold_start(("0001",), top_n=10):
            self.assertIn(row["isbn"], self.catalog)
        self.assertEqual(len(set(self.isbns(
            self.model.recommend_for_history(["0001"], top_n=10)))), 5)

    def test_min_df_controls_retained_terms(self):
        lenient = ContentBasedRecommender(self.books, min_df=1)
        self.assertTrue(lenient.is_indexable("0008"))
        self.assertGreater(lenient.vocabulary_size, self.model.vocabulary_size)
        with self.assertRaises(ValueError):
            ContentBasedRecommender(self.books, min_df=0)
        with self.assertRaises(ValueError):
            ContentBasedRecommender(self.books.drop(columns=["Publisher"]))

    def test_feature_terms_use_field_prefixes(self):
        terms = dict(self.model.feature_terms("0001"))
        self.assertIn("t:mystery", terms)
        self.assertIn("a:ada", terms)
        self.assertIn("p:press", terms)
        self.assertIn("d:1990s", terms)
        history_row = self.model.recommend_for_history(["0001"], top_n=1)[0]
        self.assertIn("your liked", history_row["explanation"])
        self.assertIn(
            "0001",
            self.isbns(self.model.recommend_for_history(["0002"], top_n=10)),
        )


if __name__ == "__main__":
    unittest.main()
