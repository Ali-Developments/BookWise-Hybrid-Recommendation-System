"""Check strict metadata matching and deterministic knowledge-based ranking."""

import unittest

import pandas as pd

from src.recommenders.knowledge_based import KnowledgeBasedRecommender, KnowledgeQuery


class KnowledgeBasedTests(unittest.TestCase):
    def setUp(self):
        self.books = pd.DataFrame([
            ("0002", "The [Mystery]", "Ada Gray", "Press A", 2000, False),
            ("0001", "Second Mystery", "Ada Gray", "Press B", 1999, False),
            ("0003", "Mystery West", "Other Author", "Press A", 2001, False),
            ("0004", "Mystery History", "Ada Gray", None, None, False),
            ("0005", "Mystery Misaligned", "Ada Gray", "Press A", 2000, True),
            ("0006", None, "Ada Gray", "Press A", 2000, False),
            ("0007", "Mystery Uncredited", None, "Press A", 2000, False),
        ], columns=KnowledgeBasedRecommender.SCHEMA).astype(KnowledgeBasedRecommender.SCHEMA)
        self.model = KnowledgeBasedRecommender(self.books)

    def keys(self, query, **options):
        return [book["isbn"] for book in self.model.recommend(query, **options)]

    def test_constraints_are_conjunctive_and_years_inclusive(self):
        self.assertEqual(self.keys(KnowledgeQuery(author=" ADA  GRAY ", publisher="Press A",
                                                  year_from=2000, year_to=2000)), ["0002"])

    def test_title_phrase_is_literal(self):
        self.assertEqual(self.keys(KnowledgeQuery(title_contains="[mystery]")), ["0002"])
        self.assertEqual(self.keys(KnowledgeQuery(title_contains=".*")), [])

    def test_preferences_rank_without_relaxing_requirements(self):
        query = KnowledgeQuery(author="Ada Gray", preferred_publishers=("press a",))
        results = self.model.recommend(query)
        self.assertEqual([row["isbn"] for row in results], ["0002", "0001", "0004"])
        self.assertEqual(results[0]["matched_constraints"], ["author"])
        self.assertEqual(results[0]["matched_preferences"], ["publisher"])
        self.assertEqual(results[0]["preference_score"], 1)

    def test_preference_only_requires_a_match(self):
        self.assertEqual(self.keys(KnowledgeQuery(preferred_authors=("missing author",))), [])
        query = KnowledgeQuery(preferred_authors=("Ada Gray", "ada gray"),
                               preferred_publishers=("Press A",))
        results = self.model.recommend(query)
        self.assertEqual(results[0]["isbn"], "0002")
        self.assertEqual(results[0]["preference_score"], 2)
        self.assertTrue(all(book["preference_score"] > 0 for book in results))

    def test_missing_metadata_and_suspect_rows(self):
        results = self.model.recommend(KnowledgeQuery(title_contains="mystery"))
        indexed = {book["isbn"]: book for book in results}
        self.assertIsNone(indexed["0004"]["publication_year"])
        self.assertIsNone(indexed["0007"]["author"])
        self.assertNotIn("0005", indexed)
        self.assertNotIn("0006", indexed)
        self.assertNotIn("0004", self.keys(KnowledgeQuery(title_contains="mystery", year_to=2026)))

    def test_impossible_query_returns_no_results(self):
        self.assertEqual(self.keys(KnowledgeQuery(author="Other Author", publisher="Press B")), [])

    def test_top_n_exclusions_and_input_preservation(self):
        original = self.books.copy(deep=True)
        query = KnowledgeQuery(title_contains="mystery")
        self.assertEqual(self.keys(query, top_n=2, exclude_isbns=("0001",)), ["0002", "0003"])
        self.assertEqual(self.keys(query, top_n=2, exclude_isbns=("1",)), ["0001", "0002"])
        self.assertEqual(self.model.recommend(query), self.model.recommend(query))
        pd.testing.assert_frame_equal(self.books, original)

    def test_invalid_query_and_catalog(self):
        for options in ({}, {"author": " "}, {"year_to": 2027}, {"year_from": True},
                        {"year_from": 2000, "year_to": 1999}, {"preferred_authors": "Ada Gray"}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                KnowledgeQuery(**options)
        with self.assertRaises(ValueError):
            self.model.recommend(KnowledgeQuery(author="Ada Gray"), top_n=0)
        with self.assertRaises(ValueError):
            KnowledgeBasedRecommender(pd.concat([self.books, self.books]))


if __name__ == "__main__":
    unittest.main()
