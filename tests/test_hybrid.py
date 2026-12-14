"""Hybrid engine tests: routing, fusion math, constraints, and fallbacks.

Covers the Phase 08 validation list: individual recommender integration,
missing components, deduplication, hard knowledge constraints, history
exclusion, new users, new books, incomplete demographics, invalid requests,
weight configuration, rank fusion correctness, determinism, fallback
behavior, and leakage of history into results.
"""

import unittest

import pandas as pd

from src.recommenders.collaborative import CollaborativeRecommender
from src.recommenders.content_based import ContentBasedRecommender
from src.recommenders.demographic import (
    DemographicConfig, DemographicRecommender,
)
from src.recommenders.hybrid import (
    SCENARIOS, STRATEGIES, HybridConfig, HybridRequest, HybridRecommender,
    has_constraints, route_scenario,
)
from src.recommenders.knowledge_based import (
    KnowledgeBasedRecommender, KnowledgeQuery,
)
from src.recommenders.matrix_factorization import ExplicitMatrixFactorization


# ---------------------------------------------------------------------
# Fixtures: one tiny catalog shared by every component
# ---------------------------------------------------------------------
BOOK_ROWS = [
    ("0001", "The Mystery of the Old House", "Ada Gray", "Press A", 1990, False),
    ("0002", "Mystery at Sea", "Ada Gray", "Press B", 1991, False),
    ("0003", "The Mystery of the New House", "Bob Shaw", "Press A", 2000, False),
    ("0004", "Cooking Fresh", "Cara Lee", "Press C", 1992, False),
    ("0005", "Garden Cooking", None, "Press C", None, False),
    ("0006", "Garden Mystery", "Ada Gray", "Press A", 2001, False),
    ("0007", "Mystery Suspect", "Ada Gray", "Press A", 1993, True),
    ("0008", "Qxwzv Jkmpq", "Zed Zee", "Zyxwvium", 1806, False),
    ("0009", "Unrated Mystery", "Bob Shaw", "Press A", 2005, False),
    ("0010", "Unrated Cooking", "Cara Lee", "Press C", 2010, False),
]

INTERACTIONS = [
    (1, "0001", 10), (1, "0002", 8), (1, "0004", 6),
    (2, "0001", 8), (2, "0002", 9), (2, "0005", 5),
    (3, "0001", 7), (3, "0003", 8), (3, "0004", 6),
    (4, "0002", 6), (4, "0003", 9), (4, "0006", 7),
    (5, "0001", 9), (5, "0004", 7), (5, "0006", 8),
    (6, "0005", 3), (6, "0006", 4), (6, "0007", 5),
    (7, "0003", 9), (7, "0007", 6), (7, "0002", 7),
]

LONDON = "london, england, united kingdom"
TORONTO = "toronto, ontario, canada"


def make_books():
    return pd.DataFrame(
        BOOK_ROWS, columns=ContentBasedRecommender.SCHEMA,
    ).astype(ContentBasedRecommender.SCHEMA)


def letter_catalog():
    """Catalog authority for controller fixtures that use short identifiers."""
    return pd.DataFrame({"ISBN": ["A", "B", "C", "D", "P1", "P2", "P3", "P4"]})


def make_interactions():
    return pd.DataFrame(
        INTERACTIONS, columns=["User-ID", "ISBN", "Book-Rating"],
    )


class FakeModel:
    """Deterministic stand-in with the CollaborativeRecommender protocol."""

    def __init__(self, name, items, scores=None, signal="explicit",
                 known_users=(), history_item=None, popularity_items=None):
        self.name = name
        self._items = list(items)
        self._scores = dict(scores or {})
        self.signal = signal
        self._known = set(known_users)
        self._history_item = history_item
        self._popularity_items = (
            list(popularity_items) if popularity_items is not None
            else list(items)
        )

    @property
    def items(self):
        return tuple(self._items)

    def user_history(self, user_id):
        if user_id not in self._known:
            raise ValueError(f"unknown user {user_id!r}")
        if self._history_item is None:
            return {}
        return {self._history_item: 9.0}

    def _rows(self, exclude_isbns):
        excluded = set(exclude_isbns)
        rows = []
        for isbn in self._items:
            if isbn in excluded:
                continue
            rows.append({
                "isbn": isbn,
                "score": float(self._scores.get(isbn, 5.0)),
                "explanation": f"{self.name} evidence for {isbn}",
                "fallback_level": None,
            })
        return rows

    def recommend(self, user_id=None, *, history=None, top_n=10,
                  exclude_isbns=(), fallback=True):
        return self._rows(exclude_isbns)[:top_n]

    def popularity(self, *, top_n=10, exclude_isbns=()):
        excluded = set(exclude_isbns)
        rows = [
            {"isbn": isbn, "score": float(self._scores.get(isbn, 5.0)),
             "explanation": "Training popularity",
             "fallback_level": "popularity"}
            for isbn in self._popularity_items if isbn not in excluded
        ]
        rows.sort(key=lambda row: (-row["score"], row["isbn"]))
        return rows[:top_n]


class FakeContent:
    """Content stand-in exposing the three content entry points."""

    def __init__(self, items):
        self._items = set(items)

    @property
    def items(self):
        return tuple(sorted(self._items))

    def is_indexable(self, isbn):
        return isbn in self._items

    def similar_books(self, isbn, *, top_n=10, exclude_isbns=()):
        if isbn not in self._items:
            raise ValueError(f"unknown ISBN {isbn!r}")
        excluded = set(exclude_isbns) | {isbn}
        return [
            {"isbn": other, "similarity": 0.5, "score": 0.5,
             "explanation": f"cosine similarity to {isbn}",
             "fallback_level": None}
            for other in sorted(self._items - excluded)[:top_n]
        ]

    def recommend_for_history(self, history, *, top_n=10, exclude_isbns=()):
        excluded = set(exclude_isbns) | set(history)
        return [
            {"isbn": other, "similarity": 0.4, "score": 0.4,
             "explanation": "profile cosine", "fallback_level": None}
            for other in sorted(self._items - excluded)[:top_n]
        ]

    def cold_start(self, rated_isbns=(), *, top_n=10, exclude_isbns=()):
        excluded = set(exclude_isbns) | set(rated_isbns)
        return [
            {"isbn": other, "similarity": 0.3, "score": 0.3,
             "explanation": "metadata distinctiveness", "fallback_level": None}
            for other in sorted(self._items - excluded)[:top_n]
        ]


# ---------------------------------------------------------------------
# Scenario routing (pure)
# ---------------------------------------------------------------------
class RoutingTests(unittest.TestCase):
    def test_all_eight_scenarios_are_reachable_and_distinct(self):
        cases = [
            ({"has_constraints": True}, "S5_explicit_preferences"),
            ({"query_isbn": True}, "S7_new_book"),
            ({"history_supplied": True, "history_usable": False},
             "S8_no_usable_history"),
            ({"history_supplied": True, "history_usable": True},
             "S4_liked_books"),
            ({"user_known": True}, "S1_existing_user"),
            ({"user_supplied": True}, "S6_incomplete_information"),
            ({"has_demographics": True}, "S2_new_user_demographics"),
            ({}, "S3_new_user_without_demographics"),
        ]
        for facts, expected in cases:
            with self.subTest(facts=facts):
                self.assertEqual(route_scenario(facts), expected)
        self.assertEqual(len(SCENARIOS), 8)
        self.assertEqual(len(set(SCENARIOS)), 8)
        self.assertEqual(set(SCENARIOS), {expected for _, expected in cases})

    def test_precedence_is_first_match_wins(self):
        # Constraints outrank everything, then the seed book, then history.
        self.assertEqual(
            route_scenario({"has_constraints": True, "query_isbn": True,
                            "user_known": True}),
            "S5_explicit_preferences",
        )
        self.assertEqual(
            route_scenario({"query_isbn": True, "history_supplied": True,
                            "history_usable": True, "user_known": True}),
            "S7_new_book",
        )
        self.assertEqual(
            route_scenario({"history_supplied": True, "history_usable": True,
                            "user_known": True}),
            "S4_liked_books",
        )

    def test_has_constraints_detects_filters_and_preferences(self):
        # KnowledgeQuery itself requires at least one constraint or
        # preference, so only the absent-query case is unconstrained.
        self.assertFalse(has_constraints(None))
        self.assertTrue(has_constraints(KnowledgeQuery(author="Ada Gray")))
        self.assertTrue(has_constraints(KnowledgeQuery(year_from=1990)))
        self.assertTrue(has_constraints(
            KnowledgeQuery(preferred_authors=("Ada Gray",))))
        self.assertTrue(has_constraints(
            KnowledgeQuery(preferred_publishers=("Press A",))))


# ---------------------------------------------------------------------
# Configuration and request validation
# ---------------------------------------------------------------------
class ValidationTests(unittest.TestCase):
    def test_construction_requires_a_component(self):
        with self.assertRaises(ValueError):
            HybridRecommender()

    def test_configuration_validation(self):
        with self.assertRaises(ValueError):
            HybridConfig(strategy="magic")
        with self.assertRaises(ValueError):
            HybridConfig(rrf_k=0)
        with self.assertRaises(ValueError):
            HybridConfig(pool_per_source=0)
        with self.assertRaises(ValueError):
            HybridConfig(weights={"collaborative": -1})
        with self.assertRaises(ValueError):
            HybridConfig(weights={"collaborative": "heavy"})
        with self.assertRaises(ValueError):
            HybridConfig(weights={"collaborative": 0, "content": 0})
        with self.assertRaises(ValueError):
            HybridRecommender(content=FakeContent(["0001"]), config="rrf")
        with self.assertRaises(ValueError):
            HybridRecommender(content=FakeContent(["0001"]),
                              popularity=object())

    def test_request_validation(self):
        for kwargs in (
            {"top_n": 0}, {"top_n": True}, {"user_id": "7"},
            {"user_id": True}, {"age": 4}, {"age": 101}, {"age": "22"},
            {"location": ""}, {"query_isbn": ""}, {"knowledge_query": "x"},
            {"history": "0001"}, {"history": {"": 9}},
            {"history": {"0001": "high"}},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                HybridRequest(**kwargs)

    def test_invalid_recommendation_calls_raise(self):
        engine = HybridRecommender(content=ContentBasedRecommender(make_books()))
        with self.assertRaises(ValueError):
            engine.recommend({"user_id": 7})
        with self.assertRaises(ValueError):
            engine.recommend(HybridRequest(query_isbn="ZZZZZZZZZZ"))

    def test_explicit_signal_semantics_are_enforced(self):
        books = make_books()
        collab = CollaborativeRecommender(
            make_interactions(), signal="explicit",
            min_item_support=1, min_pair_count=1,
        )
        engine = HybridRecommender(collaborative=collab, catalog=books)
        with self.assertRaises(ValueError):
            engine.recommend(HybridRequest(history=["0001"]))
        for rating in (0, 11, None, "8"):
            with self.subTest(rating=rating), self.assertRaises(ValueError):
                engine.recommend(HybridRequest(history={"0001": rating}))
        # Valid explicit history is accepted.
        result = engine.recommend(HybridRequest(history={"0001": 9}))
        self.assertEqual(result["scenario"], "S4_liked_books")
        self.assertGreater(len(result["items"]), 0)


# ---------------------------------------------------------------------
# Real-component integration: every recommender participates
# ---------------------------------------------------------------------
class RealComponentIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.books = make_books()
        cls.interactions = make_interactions()
        cls.collab = CollaborativeRecommender(
            cls.interactions, signal="explicit",
            min_item_support=1, min_pair_count=1,
        )
        cls.mf = ExplicitMatrixFactorization(
            cls.interactions, factors=4, epochs=3,
        )
        cls.mf.fit()
        cls.content = ContentBasedRecommender(cls.books)
        cls.knowledge = KnowledgeBasedRecommender(
            cls.books.astype(KnowledgeBasedRecommender.SCHEMA),
        )
        users = pd.DataFrame([
            ("a", 22, LONDON), ("b", 21, LONDON),
            ("c", 22, TORONTO), ("d", 57, TORONTO),
        ], columns=["User-ID", "Age-Clean", "Location"])
        ratings = pd.DataFrame([
            ("a", "0001", 10), ("b", "0001", 10), ("a", "0002", 8),
            ("c", "0002", 9), ("d", "0003", 6), ("d", "0004", 7),
        ], columns=["User-ID", "ISBN", "Book-Rating"])
        config = DemographicConfig(min_cohort_users=2, min_cohort_ratings=2,
                                   min_book_ratings=1, prior_strength=2)
        cls.demographic = DemographicRecommender(
            cls.books, users, ratings, config,
        )
        cls.engine = HybridRecommender(
            collaborative=cls.collab, matrix_factorization=cls.mf,
            content=cls.content, knowledge=cls.knowledge,
            demographic=cls.demographic,
        )

    @staticmethod
    def isbns(result):
        return [item["isbn"] for item in result["items"]]

    def assert_schema(self, result):
        for item in result["items"]:
            for key in ("isbn", "title", "author", "score", "rank",
                        "contributing", "explanation", "fallback_level"):
                self.assertIn(key, item)
            self.assertIsInstance(item["score"], float)
            self.assertIsInstance(item["contributing"], list)
            self.assertTrue(item["explanation"])

    def test_scenario_1_existing_user(self):
        result = self.engine.recommend(HybridRequest(user_id=7, top_n=8))
        self.assertEqual(result["scenario"], "S1_existing_user")
        self.assert_schema(result)
        isbns = self.isbns(result)
        self.assertEqual(len(isbns), len(set(isbns)))
        history = set(self.collab.user_history(7))
        self.assertTrue(history.isdisjoint(isbns))
        self.assertEqual(result["diagnostics"]["history_excluded"],
                         len(history))
        sources = {entry["source"] for item in result["items"]
                   for entry in item["contributing"]}
        self.assertIn("collaborative", sources)
        self.assertIn("matrix_factorization", sources)
        self.assertIn("content", sources)
        # Demographics are out of scope for scenario 1 even if supplied.
        with_age = self.engine.recommend(
            HybridRequest(user_id=7, age=22, top_n=8))
        self.assertEqual(with_age["diagnostics"]["ignored_inputs"],
                         ["demographics"])
        self.assertNotIn("demographic", {
            entry["source"] for item in with_age["items"]
            for entry in item["contributing"]})

    def test_scenario_2_new_user_with_demographics(self):
        result = self.engine.recommend(HybridRequest(age=22, top_n=8))
        self.assertEqual(result["scenario"], "S2_new_user_demographics")
        self.assert_schema(result)
        sources = {entry["source"] for item in result["items"]
                   for entry in item["contributing"]}
        self.assertIn("demographic", sources)
        self.assertIn("content", sources)

    def test_scenario_3_new_user_without_demographics(self):
        result = self.engine.recommend(HybridRequest(top_n=8))
        self.assertEqual(result["scenario"],
                         "S3_new_user_without_demographics")
        self.assert_schema(result)
        self.assertGreater(len(result["items"]), 0)
        self.assertEqual(result["diagnostics"]["sources"]["collaborative"]
                         ["status"], "no_user_signal")

    def test_scenario_4_user_with_liked_books(self):
        liked = {"0004": 9, "0005": 7}
        result = self.engine.recommend(HybridRequest(history=liked, top_n=8))
        self.assertEqual(result["scenario"], "S4_liked_books")
        self.assert_schema(result)
        self.assertTrue(set(liked).isdisjoint(self.isbns(result)))
        sources = {entry["source"] for item in result["items"]
                   for entry in item["contributing"]}
        self.assertIn("content", sources)

    def test_scenario_5_knowledge_constraints_hold(self):
        query = KnowledgeQuery(author="Ada Gray")
        allowed = {
            row["ISBN"] for _, row in self.books.iterrows()
            if pd.notna(row["Book-Author"]) and row["Book-Author"] == "Ada Gray"
        }
        result = self.engine.recommend(
            HybridRequest(user_id=7, knowledge_query=query, top_n=10))
        self.assertEqual(result["scenario"], "S5_explicit_preferences")
        self.assertTrue(result["diagnostics"]["constraint_applied"])
        self.assertTrue(set(self.isbns(result)) <= allowed)
        sources = {entry["source"] for item in result["items"]
                   for entry in item["contributing"]}
        self.assertIn("knowledge", sources)

    def test_scenario_5_unsatisfiable_constraint_returns_empty(self):
        result = self.engine.recommend(
            HybridRequest(knowledge_query=KnowledgeQuery(author="Nobody")))
        self.assertEqual(result["scenario"], "S5_explicit_preferences")
        self.assertEqual(result["items"], [])
        self.assertTrue(result["diagnostics"]["constraint_applied"])

    def test_scenario_6_incomplete_information_does_not_fail(self):
        result = self.engine.recommend(HybridRequest(user_id=999999,
                                                     top_n=8))
        self.assertEqual(result["scenario"], "S6_incomplete_information")
        self.assert_schema(result)
        self.assertGreater(len(result["items"]), 0)
        self.assertEqual(result["diagnostics"]["sources"]["collaborative"]
                         ["status"], "no_user_signal")

    def test_scenario_7_new_unrated_book_seed(self):
        result = self.engine.recommend(
            HybridRequest(query_isbn="0009", top_n=6))
        self.assertEqual(result["scenario"], "S7_new_book")
        self.assert_schema(result)
        self.assertNotIn("0009", self.isbns(result))
        sources = {entry["source"] for item in result["items"]
                   for entry in item["contributing"]}
        self.assertIn("content", sources)

    def test_scenario_8_unusable_history_returns_fallback(self):
        result = self.engine.recommend(
            HybridRequest(history={"ZZZZZZZZZZ": 9}, top_n=8))
        self.assertEqual(result["scenario"], "S8_no_usable_history")
        self.assert_schema(result)
        self.assertGreater(len(result["items"]), 0)

    def test_metadata_is_taken_from_the_catalog_never_invented(self):
        result = self.engine.recommend(HybridRequest(user_id=7, top_n=5))
        lookup = self.books.set_index("ISBN")
        for item in result["items"]:
            self.assertEqual(item["title"],
                             lookup.loc[item["isbn"], "Book-Title"])
            author = lookup.loc[item["isbn"], "Book-Author"]
            self.assertEqual(
                item["author"],
                None if pd.isna(author) else author,
            )

    def test_rank_is_dense_and_scores_are_nondecreasing(self):
        result = self.engine.recommend(HybridRequest(user_id=7, top_n=6))
        ranks = [item["rank"] for item in result["items"]]
        self.assertEqual(ranks, list(range(1, len(ranks) + 1)))
        scores = [item["score"] for item in result["items"]]
        self.assertEqual(scores, sorted(scores, reverse=True))


# ---------------------------------------------------------------------
# Individual component integration and missing-component degradation
# ---------------------------------------------------------------------
class ComponentIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.books = make_books()
        cls.collab = CollaborativeRecommender(
            make_interactions(), signal="explicit",
            min_item_support=1, min_pair_count=1,
        )
        cls.content = ContentBasedRecommender(cls.books)
        cls.knowledge = KnowledgeBasedRecommender(
            cls.books.astype(KnowledgeBasedRecommender.SCHEMA),
        )

    def test_collaborative_only_engine(self):
        engine = HybridRecommender(collaborative=self.collab, catalog=self.books)
        result = engine.recommend(HybridRequest(user_id=7, top_n=5))
        self.assertEqual(result["scenario"], "S1_existing_user")
        self.assertGreater(len(result["items"]), 0)
        self.assertEqual(result["diagnostics"]["sources"]["content"],
                         {"status": "absent", "returned": 0})

    def test_matrix_factorization_only_engine(self):
        mf = ExplicitMatrixFactorization(make_interactions(),
                                         factors=4, epochs=2)
        mf.fit()
        engine = HybridRecommender(matrix_factorization=mf, catalog=self.books)
        result = engine.recommend(HybridRequest(user_id=7, top_n=5))
        self.assertEqual(result["scenario"], "S1_existing_user")
        self.assertGreater(len(result["items"]), 0)

    def test_content_only_engine(self):
        engine = HybridRecommender(content=FakeContent(
            [row[0] for row in BOOK_ROWS]), catalog=self.books)
        result = engine.recommend(HybridRequest(user_id=9, top_n=5))
        self.assertEqual(result["scenario"], "S6_incomplete_information")
        self.assertGreater(len(result["items"]), 0)
        self.assertEqual(
            result["diagnostics"]["sources"]["collaborative"],
            {"status": "absent", "returned": 0},
        )

    def test_knowledge_only_engine(self):
        engine = HybridRecommender(knowledge=self.knowledge)
        result = engine.recommend(
            HybridRequest(knowledge_query=KnowledgeQuery(author="Ada Gray"),
                          top_n=5))
        self.assertEqual(result["scenario"], "S5_explicit_preferences")
        self.assertGreater(len(result["items"]), 0)

    def test_demographic_only_engine(self):
        users = pd.DataFrame([
            ("a", 22, LONDON), ("b", 21, LONDON),
        ], columns=["User-ID", "Age-Clean", "Location"])
        ratings = pd.DataFrame([
            ("a", "0001", 10), ("b", "0001", 10), ("a", "0002", 8),
        ], columns=["User-ID", "ISBN", "Book-Rating"])
        config = DemographicConfig(min_cohort_users=2, min_cohort_ratings=2,
                                   min_book_ratings=1, prior_strength=2)
        demographic = DemographicRecommender(self.books, users, ratings,
                                             config)
        engine = HybridRecommender(demographic=demographic)
        result = engine.recommend(HybridRequest(age=22, top_n=5))
        self.assertEqual(result["scenario"], "S2_new_user_demographics")
        self.assertGreater(len(result["items"]), 0)

    def test_every_absent_component_is_reported_not_raised(self):
        engine = HybridRecommender(content=self.content)
        result = engine.recommend(HybridRequest(top_n=3))
        statuses = result["diagnostics"]["sources"]
        self.assertEqual(statuses["collaborative"]["status"], "absent")
        self.assertEqual(statuses["matrix_factorization"]["status"], "absent")
        self.assertEqual(statuses["demographic"]["status"], "absent")
        self.assertEqual(statuses["knowledge"]["status"], "absent")


# ---------------------------------------------------------------------
# Fusion mathematics on controlled rankings
# ---------------------------------------------------------------------
class FusionMathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Collaborative ranks A, B, C; matrix factorization ranks B, C, D.
        cls.collab = FakeModel(
            "collaborative", ["A", "B", "C"],
            scores={"A": 10.0, "B": 8.0, "C": 6.0},
            known_users={7},
        )
        cls.mf = FakeModel(
            "matrix_factorization", ["B", "C", "D"],
            scores={"B": 10.0, "C": 8.0, "D": 6.0},
            known_users={7},
        )

    def engine(self, **config):
        return HybridRecommender(collaborative=self.collab,
                                 matrix_factorization=self.mf,
                                 catalog=letter_catalog(),
                                 config=HybridConfig(**config))

    def scores(self, engine):
        result = engine.recommend(HybridRequest(user_id=7, top_n=4))
        return {item["isbn"]: item["score"] for item in result["items"]}

    def test_rrf_matches_hand_computation(self):
        # Weights normalize to 0.5 per active source, k = 60.
        expected = {
            "A": 0.5 / 61,
            "B": 0.5 / 62 + 0.5 / 61,
            "C": 0.5 / 63 + 0.5 / 62,
            "D": 0.5 / 63,
        }
        observed = self.scores(self.engine(strategy="rrf"))
        for isbn, value in expected.items():
            with self.subTest(isbn=isbn):
                self.assertAlmostEqual(observed[isbn], value, places=12)
        self.assertEqual(max(observed, key=observed.get), "B")

    def test_borda_matches_hand_computation(self):
        # size = 3 candidates per source; contribution (size - rank + 1)/size.
        expected = {
            "A": 0.5 * 3 / 3,
            "B": 0.5 * 2 / 3 + 0.5 * 3 / 3,
            "C": 0.5 * 1 / 3 + 0.5 * 2 / 3,
            "D": 0.5 * 1 / 3,
        }
        observed = self.scores(self.engine(strategy="borda"))
        for isbn, value in expected.items():
            with self.subTest(isbn=isbn):
                self.assertAlmostEqual(observed[isbn], value, places=12)
        self.assertEqual(max(observed, key=observed.get), "B")

    def test_weighted_score_matches_hand_computation(self):
        # min-max per source: collaborative A=1, B=1/2, C=0;
        # matrix factorization B=1, C=1/2, D=0.
        expected = {
            "A": 0.5 * 1.0,
            "B": 0.5 * 0.5 + 0.5 * 1.0,
            "C": 0.5 * 0.0 + 0.5 * 0.5,
            "D": 0.0,
        }
        observed = self.scores(self.engine(strategy="weighted_score"))
        for isbn, value in expected.items():
            with self.subTest(isbn=isbn):
                self.assertAlmostEqual(observed[isbn], value, places=12)

    def test_configured_weights_shift_the_ranking(self):
        # Zeroing the collaborative weight must drop its exclusive leader A
        # below the matrix-factorization candidates.
        weights = {"collaborative": 0.0, "matrix_factorization": 1.0}
        engine = self.engine(strategy="weighted_score", weights=weights)
        observed = self.scores(engine)
        self.assertAlmostEqual(observed["B"], 1.0, places=12)
        self.assertAlmostEqual(observed["C"], 0.5, places=12)
        self.assertAlmostEqual(observed["A"], 0.0, places=12)
        order = [item["isbn"] for item in
                 engine.recommend(HybridRequest(user_id=7, top_n=4))["items"]]
        self.assertEqual(order[0], "B")
        self.assertLess(order.index("C"), order.index("A"))

    def test_strategies_are_selectable_and_deterministic(self):
        for strategy in STRATEGIES:
            engine = self.engine(strategy=strategy)
            first = engine.recommend(HybridRequest(user_id=7, top_n=4))
            second = engine.recommend(HybridRequest(user_id=7, top_n=4))
            with self.subTest(strategy=strategy):
                self.assertEqual(first["items"], second["items"])
                self.assertEqual(first["strategy"], strategy)

    def test_equal_scores_break_ties_by_ascending_isbn(self):
        # Mirrored rankings give A and B identical fused scores and identical
        # source counts, so only the ISBN tie-break decides.
        collab = FakeModel("collaborative", ["A", "B"], known_users={7})
        mf = FakeModel("matrix_factorization", ["B", "A"], known_users={7})
        engine = HybridRecommender(collaborative=collab,
                                   matrix_factorization=mf, catalog=letter_catalog())
        result = engine.recommend(HybridRequest(user_id=7, top_n=2))
        isbns = [item["isbn"] for item in result["items"]]
        self.assertEqual(isbns, ["A", "B"])
        self.assertAlmostEqual(result["items"][0]["score"],
                               result["items"][1]["score"], places=12)


# ---------------------------------------------------------------------
# Deduplication, exclusion, fallback, leakage
# ---------------------------------------------------------------------
class BehaviorTests(unittest.TestCase):
    def test_popularity_fill_preserves_provider_order(self):
        engine = HybridRecommender(
            knowledge=KnowledgeBasedRecommender(make_books()),
            catalog=letter_catalog(),
            popularity=FakeModel("popularity", ["C", "B", "A"], scores={"C": 10, "B": 9}),
            config=HybridConfig(popularity_in_cold_pool=False),
        )
        result = engine.recommend(HybridRequest(top_n=2))
        self.assertEqual([row["isbn"] for row in result["items"]], ["C", "B"])

    def test_stored_implicit_touch_becomes_content_evidence(self):
        class ImplicitReader(FakeModel):
            def user_history(self, user_id):
                return {"A": 0.0}

        class RecordingContent(FakeContent):
            def recommend_for_history(self, history, **options):
                self.received_history = history.copy()
                return super().recommend_for_history(history, **options)

        reader = ImplicitReader("implicit", ["A", "B"], signal="implicit", known_users=(1,))
        content = RecordingContent(["A", "B"])
        engine = HybridRecommender(collaborative=reader, content=content, catalog=letter_catalog())
        result = engine.recommend(HybridRequest(user_id=1))
        self.assertEqual(content.received_history, {"A": 1.0})
        self.assertNotIn("A", [row["isbn"] for row in result["items"]])

    def test_missing_knowledge_component_fails_closed(self):
        engine = HybridRecommender(collaborative=FakeModel("collaborative", ["A"]))
        result = engine.recommend(HybridRequest(knowledge_query=KnowledgeQuery(author="Unknown")))
        self.assertEqual(result["items"], [])
        self.assertTrue(result["diagnostics"]["constraint_applied"])
        self.assertEqual(result["diagnostics"]["sources"]["knowledge"]["status"], "absent")

    def test_same_isbn_from_three_sources_is_one_item(self):
        collab = FakeModel("collaborative", ["A", "B", "C", "D"],
                           known_users={7})
        mf = FakeModel("matrix_factorization", ["D", "B", "C", "A"],
                       known_users={7})
        content = FakeContent(["A", "B", "C", "D"])
        engine = HybridRecommender(collaborative=collab,
                                   matrix_factorization=mf, content=content, catalog=letter_catalog())
        result = engine.recommend(
            HybridRequest(history={"A": 9}, top_n=3))
        self.assertEqual(result["scenario"], "S4_liked_books")
        isbns = [item["isbn"] for item in result["items"]]
        self.assertEqual(len(isbns), len(set(isbns)))
        self.assertEqual(len(result["items"]), 3)
        self.assertNotIn("A", isbns)
        for item in result["items"]:
            self.assertEqual(
                {entry["source"] for entry in item["contributing"]},
                {"collaborative", "matrix_factorization", "content"},
            )

    def test_history_is_never_recommended_by_any_strategy(self):
        collab = FakeModel("collaborative", ["A", "B", "C", "D"],
                           known_users={7}, history_item="A")
        mf = FakeModel("matrix_factorization", ["D", "C", "B", "A"],
                       known_users={7})
        for strategy in STRATEGIES:
            engine = HybridRecommender(collaborative=collab,
                                       matrix_factorization=mf,
                                       catalog=letter_catalog(),
                                       config=HybridConfig(strategy=strategy))
            # Training history of the fake user is item A.
            result = engine.recommend(HybridRequest(user_id=7, top_n=4))
            with self.subTest(strategy=strategy):
                self.assertNotIn("A", [i["isbn"] for i in result["items"]])
            supplied = engine.recommend(
                HybridRequest(user_id=7, history={"B": 9}, top_n=4))
            with self.subTest(strategy=strategy, supplied=True):
                self.assertNotIn("B", [i["isbn"] for i in supplied["items"]])
                self.assertNotIn("A", [i["isbn"] for i in supplied["items"]])
                self.assertEqual(supplied["diagnostics"]["history_excluded"],
                                 2)

    def test_empty_sources_fall_back_to_popularity_and_are_flagged(self):
        collab = FakeModel("collaborative", [], known_users={7},
                           popularity_items=["P1", "P2", "P3", "P4"])
        mf = FakeModel("matrix_factorization", [], known_users={7})
        engine = HybridRecommender(collaborative=collab,
                                   matrix_factorization=mf, catalog=letter_catalog())
        result = engine.recommend(HybridRequest(user_id=7, top_n=4))
        self.assertEqual(len(result["items"]), 4)
        for item in result["items"]:
            self.assertEqual(item["fallback_level"], "popularity")
        self.assertEqual(result["diagnostics"]["fallback_items"], 4)

    def test_no_popularity_provider_returns_partial_list_without_error(self):
        content = FakeContent([])
        engine = HybridRecommender(content=content)
        result = engine.recommend(HybridRequest(top_n=4))
        self.assertEqual(result["items"], [])
        self.assertEqual(result["diagnostics"]["fallback_items"], 0)

    def test_fallback_respects_hard_constraints(self):
        # Knowledge constrains the world to one book; popularity filler must
        # not smuggle in a forbidden ISBN.
        books = pd.DataFrame(
            BOOK_ROWS, columns=KnowledgeBasedRecommender.SCHEMA,
        ).astype(KnowledgeBasedRecommender.SCHEMA)
        knowledge = KnowledgeBasedRecommender(books)
        collab = FakeModel("collaborative", [row[0] for row in BOOK_ROWS],
                           known_users={7})
        engine = HybridRecommender(collaborative=collab, knowledge=knowledge)
        result = engine.recommend(
            HybridRequest(user_id=7,
                          knowledge_query=KnowledgeQuery(author="Cara Lee"),
                          top_n=10))
        allowed = {"0004", "0010"}
        self.assertTrue(set(i["isbn"] for i in result["items"]) <= allowed)

    def test_cold_pool_popularity_is_a_source_not_a_fallback_flag(self):
        collab = FakeModel("collaborative", ["A", "B"], known_users=set())
        engine = HybridRecommender(collaborative=collab, catalog=letter_catalog())
        result = engine.recommend(HybridRequest(top_n=2))
        self.assertEqual(result["scenario"],
                         "S3_new_user_without_demographics")
        self.assertEqual(result["diagnostics"]["fallback_items"], 0)
        for item in result["items"]:
            self.assertIn("popularity",
                          [entry["source"] for entry in item["contributing"]])


class ServingReliabilityTests(unittest.TestCase):
    class UnfilteredProvider(FakeModel):
        def recommend(self, *args, **kwargs):
            return [{"isbn": isbn, "score": 2} for isbn in self._items]

        def popularity(self, **kwargs):
            return self.recommend()

    class UnfilteredContent(FakeContent):
        def cold_start(self, **kwargs):
            return [{"isbn": "OUTSIDE"}, None, {}, {"isbn": 1}, {"isbn": "A"}]

    @staticmethod
    def isbns(result):
        return [item["isbn"] for item in result["items"]]

    def test_candidate_sources_drop_unknown_and_malformed_items(self):
        for source in ("collaborative", "matrix_factorization"):
            with self.subTest(source=source):
                model = self.UnfilteredProvider(source, ["B", "OUTSIDE", "A"], known_users=(7,))
                for strategy in STRATEGIES:
                    engine = HybridRecommender(**{source: model}, catalog=letter_catalog(),
                                               config=HybridConfig(strategy=strategy))
                    self.assertEqual(set(self.isbns(engine.recommend(HybridRequest(user_id=7)))), {"A", "B"})
        engine = HybridRecommender(content=self.UnfilteredContent(["A"]), catalog=letter_catalog())
        self.assertEqual(self.isbns(engine.recommend(HybridRequest())), ["A"])

    def test_popularity_fallback_validates_catalog_and_keeps_order(self):
        popularity = self.UnfilteredProvider("popularity", ["OUTSIDE", "C", None, "B"])
        engine = HybridRecommender(knowledge=KnowledgeBasedRecommender(make_books()),
                                   catalog=letter_catalog(), popularity=popularity,
                                   config=HybridConfig(popularity_in_cold_pool=False))
        result = engine.recommend(HybridRequest(top_n=3))
        self.assertEqual(self.isbns(result), ["C", "B"])
        self.assertTrue(all(row["fallback_level"] == "popularity" for row in result["items"]))

    def test_all_invalid_or_missing_catalog_yield_no_items(self):
        for catalog in (letter_catalog(), None):
            model = self.UnfilteredProvider("collaborative", ["OUTSIDE"])
            engine = HybridRecommender(collaborative=model, catalog=catalog)
            self.assertEqual(engine.recommend(HybridRequest())["items"], [])
        class InvalidPayload(self.UnfilteredProvider):
            def recommend(self, *args, **kwargs):
                return None

        model = InvalidPayload("collaborative", ["A"], known_users=(7,))
        engine = HybridRecommender(collaborative=model, catalog=letter_catalog())
        self.assertEqual(engine.recommend(HybridRequest(user_id=7))["items"], [])

    def test_component_histories_form_a_global_union(self):
        class ContentWithHistory(FakeContent):
            def user_history(self, user_id):
                return {"A": 1}

        class ImplicitWithHistory(self.UnfilteredProvider):
            def user_history(self, user_id):
                return {"C": 0}

        content = ContentWithHistory(["A", "B", "C", "D"])
        cf = self.UnfilteredProvider("collaborative", ["A", "B", "C", "D"], known_users=(7,),
                                     history_item="B")
        mf = ImplicitWithHistory("implicit", ["A", "B", "C", "D"], signal="implicit")
        for sources, excluded in (({"content": content}, {"A"}), ({"collaborative": cf}, {"B"}),
                                  ({"matrix_factorization": mf}, {"C"}),
                                  ({"content": content, "collaborative": cf,
                                    "matrix_factorization": mf}, {"A", "B", "C"})):
            with self.subTest(sources=list(sources)):
                popularity = self.UnfilteredProvider("popularity", ["A", "B", "C", "D"])
                engine = HybridRecommender(**sources, catalog=letter_catalog(), popularity=popularity)
                result = engine.recommend(HybridRequest(user_id=7))
                self.assertTrue(result["items"])
                self.assertTrue(excluded.isdisjoint(self.isbns(result)))
                self.assertEqual(result["diagnostics"]["history_excluded"], len(excluded))

    def test_external_seen_items_block_all_fallback_and_do_not_affect_other_users(self):
        provider = self.UnfilteredProvider("collaborative", ["A", "B"])
        engine = HybridRecommender(collaborative=provider, catalog=letter_catalog())
        self.assertEqual(engine.recommend(HybridRequest(user_id=7, seen_isbns=("A", "B")))["items"], [])
        self.assertEqual(self.isbns(engine.recommend(HybridRequest(user_id=8))), ["A", "B"])

    def test_demographic_string_history_excludes_even_when_a_different_model_ranks(self):
        books = make_books()
        users = pd.DataFrame([("7", 25, LONDON)], columns=["User-ID", "Age-Clean", "Location"])
        ratings = pd.DataFrame([("7", "0001", 0)], columns=["User-ID", "ISBN", "Book-Rating"])
        demographic = DemographicRecommender(books, users, ratings)
        cf = self.UnfilteredProvider("collaborative", ["0001", "0002"], known_users=(7,))
        engine = HybridRecommender(collaborative=cf, demographic=demographic)
        self.assertEqual(self.isbns(engine.recommend(HybridRequest(user_id=7))), ["0002"])


if __name__ == "__main__":
    unittest.main()
