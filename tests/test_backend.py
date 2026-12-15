"""Exercise Phase 10 HTTP contracts against the real fitted recommenders."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
import pandas as pd

from src.api.config import Settings
from src.api.main import create_app
from src.api.service import RecommendationService
from tests.test_hybrid import LONDON, make_books, make_interactions


class BackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.books = make_books()
        cls.users = pd.DataFrame(
            [(str(user), 22, LONDON) for user in range(1, 9)],
            columns=["User-ID", "Age-Clean", "Location"],
        )
        ratings = make_interactions()
        ratings["User-ID"] = ratings["User-ID"].astype("string")
        ratings = pd.concat([
            ratings, pd.DataFrame([("7", "0009", 0)], columns=ratings.columns),
        ], ignore_index=True)
        cls.ratings = ratings
        cls.loader = Mock(side_effect=lambda _: RecommendationService(cls.books, cls.users, cls.ratings))
        cls.app = create_app(Settings(Path(".")), loader=cls.loader)
        client = TestClient(cls.app, raise_server_exceptions=False)
        cls.client = client.__enter__()
        cls.addClassCleanup(client.__exit__, None, None, None)
        cls.api = "/api/v1/"

    def post(self, path, payload):
        return self.client.post(self.api + path, json=payload)

    def test_lifespan_health_and_system_information(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})
        self.assertEqual(self.client.get("/health/ready").json(), {"status": "ready"})
        info = self.client.get(self.api + "system/info").json()
        self.assertEqual(info["catalog_size"], len(self.books))
        self.assertEqual(info["registered_users"], len(self.users))
        self.assertEqual(info["observed_interactions"], len(self.ratings))
        self.assertTrue(info["rating_prediction"])
        self.loader.assert_called_once()

    def test_hybrid_returns_real_items_and_excludes_explicit_and_implicit_history(self):
        payload = {"user_id": 7, "top_n": 5, "exclude_isbns": ["0004"]}
        response = self.post("recommendations/hybrid", payload)
        self.assertEqual(response.status_code, 200, response.text)
        items = response.json()["items"]
        returned = [item["isbn"] for item in items]
        self.assertTrue(returned)
        self.assertEqual(len(returned), len(set(returned)))
        self.assertTrue(set(returned) <= set(self.books["ISBN"]))
        seen = set(self.ratings.loc[self.ratings["User-ID"].eq("7"), "ISBN"]) | {"0004"}
        self.assertTrue(seen.isdisjoint(returned))
        self.assertEqual([item["rank"] for item in items], list(range(1, len(items) + 1)))
        self.assertTrue(all(item["explanation"] and item["contributing"] for item in items))
        self.assertEqual(response.json(), self.post("recommendations/hybrid", payload).json())

    def test_both_recommenders_satisfy_constraints(self):
        query = {"constraints": {"author": "Ada Gray", "year_to": 2000}, "top_n": 5}
        for route in ("recommendations/knowledge-based", "recommendations/hybrid"):
            with self.subTest(route=route):
                response = self.post(route, query)
                self.assertEqual(response.status_code, 200, response.text)
                items = response.json()["items"]
                self.assertTrue(items)
                self.assertTrue({item["isbn"] for item in items} <= {"0001", "0002"})
                self.assertTrue(all(item["author"] == "Ada Gray" for item in items))

    def test_hybrid_anonymous_and_no_candidates(self):
        anonymous = self.post("recommendations/hybrid", {})
        self.assertEqual(anonymous.status_code, 200, anonymous.text)
        self.assertTrue(anonymous.json()["items"])
        for route in ("recommendations/knowledge-based", "recommendations/hybrid"):
            response = self.post(route, {"constraints": {"author": "No matching author"}})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["items"], [])
            self.assertEqual(response.json()["reason"], "no_candidates")

    def test_prediction_uses_the_fitted_explicit_model(self):
        response = self.post("predictions/rating", {"user_id": 7, "isbn": "0003"})
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["isbn"], "0003")
        self.assertEqual(data["model"], "explicit_matrix_factorization")
        self.assertEqual(data["rating"], self.app.state.service.rating_model.predict_rating(7, "0003"))
        self.assertTrue(1 <= data["rating"] <= 10)

    def test_missing_user_sorted_catalog_and_prediction_support(self):
        for route, body, expected in (
            ("recommendations/hybrid", {"user_id": 99}, "unknown_user"),
            ("recommendations/hybrid", {"query_isbn": "3"}, "unknown_isbn"),
            ("recommendations/hybrid", {"history": {"3": 9}}, "unknown_isbn"),
            ("recommendations/hybrid", {"exclude_isbns": ["3"]}, "unknown_isbn"),
            ("recommendations/knowledge-based", {"constraints": {"author": "Ada Gray"},
                                                 "exclude_isbns": ["3"]}, "unknown_isbn"),
            ("predictions/rating", {"user_id": 7, "isbn": "0009"}, "rating_unavailable"),
            ("predictions/rating", {"user_id": 8, "isbn": "0003"}, "rating_unavailable"),
        ):
            with self.subTest(route=route, body=body):
                response = self.post(route, body)
                self.assertEqual(response.status_code, 404, response.text)
                self.assertEqual(response.json()["error"]["code"], expected)

    def test_request_validation_and_error_contract(self):
        for body in (
            {"user_id": "7"}, {"user_id": True}, {"user_id": -1}, {"query_isbn": 3},
            {"query_isbn": " "}, {"age": 101}, {"top_n": 51}, {"history": {"0001": 0}},
            {"constraints": {}}, {"constraints": {"year_from": 2001, "year_to": 2000}},
            {"unsupported": True}, {"query_isbn": "0001", "constraints": {"author": "Ada Gray"}},
        ):
            with self.subTest(body=body):
                response = self.post("recommendations/hybrid", body)
                self.assertEqual(response.status_code, 422, response.text)
                self.assertEqual(response.json()["error"]["code"], "invalid_request")
        malformed = self.client.post(self.api + "recommendations/hybrid", content="{",
                                     headers={"content-type": "application/json"})
        self.assertEqual(malformed.status_code, 422)

    def test_two_real_content_queries_overlap_in_one_worker(self):
        content = self.app.state.service.hybrid.components["content"]
        payloads = [{"query_isbn": "0001", "top_n": 2}, {"query_isbn": "0004", "top_n": 2}]
        expected = [self.post("recommendations/hybrid", body).json() for body in payloads]
        self.assertTrue(all(result["items"] for result in expected))
        self.assertNotEqual(expected[0], expected[1])
        barrier, release = Event(), Event()
        original = content._score_row
        index = content._idx_pos[content._row_of["0001"]]

        def interleave(row, excluded):
            scores = original(row, excluded)
            if row == index:
                barrier.set()
                if not release.wait(5):
                    raise TimeoutError("Concurrent request did not reach scoring.")
            return scores

        with patch.object(content, "_score_row", side_effect=interleave), ThreadPoolExecutor(2) as pool:
            first = pool.submit(self.post, "recommendations/hybrid", payloads[0])
            try:
                self.assertTrue(barrier.wait(5))
                second = pool.submit(self.post, "recommendations/hybrid", payloads[1]).result(timeout=5)
            finally:
                release.set()
            self.assertEqual(first.result(timeout=5).json(), expected[0])
            self.assertEqual(second.json(), expected[1])

    def test_internal_failure_and_catalog_violation_are_sanitized(self):
        engine = self.app.state.service.hybrid
        with self.assertLogs("src.api.main", level="ERROR"):
            with patch.object(engine, "recommend", side_effect=RuntimeError("private/path")):
                response = self.post("recommendations/hybrid", {})
            with patch.object(engine, "recommend", return_value={"items": [{"isbn": "OUTSIDE"}]}):
                invalid = self.post("recommendations/hybrid", {})
        self.assertEqual(response.status_code, 500)
        self.assertEqual(invalid.status_code, 500)
        self.assertEqual(response.json()["error"]["code"], "internal_error")
        self.assertNotIn("private/path", response.text)
        self.assertNotIn("OUTSIDE", invalid.text)

    def test_swagger_and_documented_response_schemas(self):
        self.assertIn("Swagger UI", self.client.get("/docs").text)
        schema = self.client.get("/openapi.json").json()
        paths = schema["paths"]
        # Serving routes plus account/activity routes plus catalog browse.
        self.assertEqual(len(paths), 16)
        self.assertIn(self.api + "catalog/books", paths)
        for route in ("recommendations/hybrid", "recommendations/knowledge-based", "predictions/rating"):
            operation = paths[self.api + route]["post"]
            self.assertTrue(operation["requestBody"]["required"])
            self.assertIn("422", operation["responses"])
            self.assertIn("500", operation["responses"])

    def test_failed_initialization_keeps_liveness_and_rejects_readiness(self):
        loader = Mock(side_effect=OSError("private/dataset"))
        with self.assertLogs("src.api.main", level="ERROR"):
            with TestClient(create_app(Settings(Path(".")), loader=loader)) as client:
                self.assertEqual(client.get("/health").status_code, 200)
                for path in ("/health/ready", self.api + "system/info"):
                    response = client.get(path)
                    self.assertEqual(response.status_code, 503)
                    self.assertEqual(response.json()["error"]["code"], "not_ready")
                    self.assertNotIn("private/dataset", response.text)
        loader.assert_called_once()

    def test_optional_mf_is_not_loaded_and_rating_reports_disabled(self):
        service = RecommendationService(self.books, self.users, self.ratings, enable_rating_model=False)
        self.assertIsNone(service.rating_model)
        with TestClient(create_app(Settings(Path("."), False), loader=lambda _: service)) as client:
            self.assertEqual(client.get("/health/ready").status_code, 200)
            self.assertFalse(client.get(self.api + "system/info").json()["rating_prediction"])
            response = client.post(self.api + "predictions/rating", json={"user_id": 7, "isbn": "0003"})
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()["error"]["code"], "prediction_disabled")


    def test_cors_preflight_and_simple_requests_follow_the_origin_policy(self):
        preflight = self.client.options(
            self.api + "recommendations/hybrid",
            headers={
                "Origin": "http://127.0.0.1:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        self.assertIn(preflight.status_code, (200, 204), preflight.text)
        self.assertEqual(preflight.headers["access-control-allow-origin"], "http://127.0.0.1:5173")
        allowed = self.client.get("/health", headers={"Origin": "http://localhost:5173"})
        self.assertEqual(allowed.headers["access-control-allow-origin"], "http://localhost:5173")
        rejected = self.client.get("/health", headers={"Origin": "http://evil.example"})
        self.assertNotIn("access-control-allow-origin", rejected.headers)
        # Same-origin requests without an Origin header stay untouched.
        self.assertNotIn("access-control-allow-origin", self.client.get("/health").headers)

    def test_cors_origins_come_from_the_environment_with_validation(self):
        from os import environ
        from unittest.mock import patch as env_patch

        with env_patch.dict(environ, {"BOOK_CORS_ORIGINS": "https://app.example , http://127.0.0.1:5173"}):
            settings = Settings.from_environment()
        self.assertEqual(settings.cors_origins,
                         ("https://app.example", "http://127.0.0.1:5173"))
        with env_patch.dict(environ, {"BOOK_CORS_ORIGINS": "app.example"}):
            with self.assertRaises(ValueError):
                Settings.from_environment()
        with env_patch.dict(environ, {"BOOK_CORS_ORIGINS": ""}):
            self.assertEqual(Settings.from_environment().cors_origins,
                             Settings.cors_origins)

    def test_catalog_books_preserves_hyphenated_metadata_fields(self):
        first_row = self.books.iloc[0]
        res = self.client.get(self.api + "catalog/books", params={"q": first_row["ISBN"], "page": 1, "page_size": 5})
        self.assertEqual(res.status_code, 200, res.text)
        items = res.json()["items"]
        self.assertTrue(items)
        item = next(row for row in items if row["isbn"] == first_row["ISBN"])
        self.assertEqual(item["title"], first_row["Book-Title"])
        self.assertEqual(item["author"], first_row["Book-Author"])
        self.assertEqual(item["publication_year"], int(first_row["Publication-Year-Clean"]))


if __name__ == "__main__":
    unittest.main()
