"""Account, session, user-state, cold-start and activity persistence tests.

Covers PART 7 verification items 1-13 against the real fitted fixture
engines and a temporary SQLite database.
"""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pandas as pd

from src.api.config import Settings
from src.api.main import create_app
from src.api.service import RecommendationService
from tests.test_hybrid import LONDON, make_books, make_interactions


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


class AccountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.books = make_books()
        cls.users = pd.DataFrame(
            [(str(user), 22, LONDON) for user in range(1, 9)],
            columns=["User-ID", "Age-Clean", "Location"],
        )
        ratings = make_interactions()
        ratings["User-ID"] = ratings["User-ID"].astype("string")
        cls.ratings = ratings
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        settings = Settings(Path("."), database_path=Path(cls.tmp.name) / "accounts.db")
        cls.loader = Mock(side_effect=lambda _: RecommendationService(cls.books, cls.users, cls.ratings))
        cls.app = create_app(settings, loader=cls.loader)
        client = TestClient(cls.app, raise_server_exceptions=False)
        cls.client = client.__enter__()
        cls.addClassCleanup(client.__exit__, None, None, None)
        cls.api = "/api/v1/"
        cls.catalog = set(cls.books["ISBN"])

    # ------------------------------------------------------------- helpers
    def post(self, path, payload, token=None):
        headers = bearer(token) if token else None
        return self.client.post(self.api + path, json=payload, headers=headers)

    def register(self, email="reader@example.com", name="Ada Reader", password="correct horse"):
        response = self.post("auth/register", {"full_name": name, "email": email,
                                               "password": password})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def authed(self, token, path, method="get", payload=None):
        call = getattr(self.client, method)
        kwargs = {"headers": bearer(token)}
        if payload is not None:
            kwargs["json"] = payload
        return call(self.api + path, **kwargs)

    # ---------------------------------------------------- 1. registration
    def test_registration_creates_account_without_dataset_identity(self):
        body = self.register(email="Mixed.Case@Example.com", name="Grace Hopper")
        self.assertIn("token", body)
        user = body["user"]
        self.assertGreaterEqual(user["id"], 1)
        self.assertEqual(user["full_name"], "Grace Hopper")
        self.assertEqual(user["email"], "mixed.case@example.com")
        self.assertRegex(user["registered_at"], r"^\d{4}-\d{2}-\d{2}T")

        me = self.authed(body["token"], "auth/me")
        self.assertEqual(me.status_code, 200, me.text)
        profile = me.json()
        self.assertEqual(profile["user"]["id"], user["id"])
        self.assertEqual(profile["state"], "new_user")
        self.assertIsNone(profile["dataset_reader_id"])
        self.assertIsNone(profile["preferences"])
        self.assertEqual(profile["history"], [])
        self.assertEqual(profile["ratings"], [])

        # Persistence and storage hygiene: no plaintext password, no raw
        # session token, and no dataset reader id assigned at signup.
        db_bytes = Path(self.app.state.accounts.store.path).read_bytes()
        self.assertNotIn(b"correct horse", db_bytes)
        self.assertNotIn(body["token"].encode(), db_bytes)
        row = self.app.state.accounts.store.user_by_id(user["id"])
        self.assertIsNone(row["dataset_reader_id"])
        self.assertNotEqual(user["id"], 7, "Account id must not mirror a dataset reader id.")

    def test_registration_schema_rejects_invalid_input(self):
        for payload in (
            {"full_name": "A", "email": "a@b.co", "password": "long enough"},
            {"full_name": "Valid Name", "email": "not-an-email", "password": "long enough"},
            {"full_name": "Valid Name", "email": "a@b.co", "password": "short"},
            {"full_name": "Valid Name", "email": "a@b.co", "password": "long enough",
             "dataset_reader_id": 7},
            {"full_name": "Valid Name", "email": "a@b.co"},
        ):
            with self.subTest(payload=payload):
                response = self.post("auth/register", payload)
                self.assertEqual(response.status_code, 422, response.text)
                self.assertEqual(response.json()["error"]["code"], "invalid_request")

    # ---------------------------------------------------- 2. duplicate email
    def test_duplicate_email_rejected_case_insensitively(self):
        self.register(email="dup@example.com")
        response = self.post("auth/register",
                             {"full_name": "Other", "email": "DUP@example.com",
                              "password": "another pass"})
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(response.json()["error"]["code"], "email_taken")

    # ---------------------------------------------------- 3/4. login, logout
    def test_login_and_password_verification(self):
        self.register(email="login@example.com", password="correct horse")
        ok = self.post("auth/login", {"email": "LOGIN@example.com",
                                      "password": "correct horse"})
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertIn("token", ok.json())
        self.assertEqual(self.authed(ok.json()["token"], "auth/me").status_code, 200)

        wrong = self.post("auth/login", {"email": "login@example.com", "password": "wrong pass"})
        self.assertEqual(wrong.status_code, 401, wrong.text)
        self.assertEqual(wrong.json()["error"]["code"], "invalid_credentials")

        unknown = self.post("auth/login", {"email": "ghost@example.com",
                                           "password": "correct horse"})
        self.assertEqual(unknown.status_code, 401, unknown.text)
        self.assertEqual(unknown.json()["error"]["code"], "invalid_credentials",
                         "Unknown email must not be distinguishable from a wrong password.")

    def test_logout_invalidates_the_session(self):
        token = self.register(email="logout@example.com")["token"]
        self.assertEqual(self.authed(token, "auth/me").status_code, 200)
        out = self.client.post(self.api + "auth/logout", headers=bearer(token))
        self.assertEqual(out.status_code, 200, out.text)
        self.assertEqual(out.json(), {"status": "ok"})
        after = self.authed(token, "auth/me")
        self.assertEqual(after.status_code, 401)
        self.assertEqual(after.json()["error"]["code"], "not_authenticated")
        again = self.client.post(self.api + "auth/logout", headers=bearer(token))
        self.assertEqual(again.status_code, 401)

    # ---------------------------------------------------- 6. protected routes
    def test_protected_routes_require_a_valid_session(self):
        for path, method in (("auth/me", "get"), ("users/me/preferences", "put"),
                             ("users/me/reader-link", "post"), ("users/me/history", "post"),
                             ("users/me/ratings", "post"),
                             ("users/me/recommendations", "post")):
            payload = {} if method == "post" else None
            for label, headers in (
                ("no header", None),
                ("garbage token", bearer("not-a-real-token")),
                ("wrong scheme", {"Authorization": "Basic dXNlcjpwYXNz"}),
            ):
                with self.subTest(path=path, label=label):
                    call = getattr(self.client, method)
                    kwargs = {"headers": headers} if headers else {}
                    if payload is not None:
                        kwargs["json"] = payload
                    response = call(self.api + path, **kwargs)
                    self.assertEqual(response.status_code, 401, response.text)
                    self.assertEqual(response.json()["error"]["code"], "not_authenticated")

    # ---------------------------------------------------- 7. new user state
    def test_new_user_detection_from_persisted_data(self):
        token = self.register(email="fresh@example.com")["token"]
        profile = self.authed(token, "auth/me").json()
        self.assertEqual(profile["state"], "new_user")
        self.assertIsNone(profile["dataset_reader_id"])
        self.assertEqual(profile["history"], [])
        self.assertEqual(profile["ratings"], [])

    # ---------------------------------------------------- 8. returning user
    def test_returning_user_detection_after_first_activity(self):
        token = self.register(email="returning@example.com")["token"]
        saved = self.authed(token, "users/me/preferences", "put",
                            {"author": "Ada Gray", "title_contains": None})
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["state"], "returning_user")
        self.assertEqual(saved.json()["preferences"], {"author": "Ada Gray",
                                                       "title_contains": None})
        # The state is recomputed from storage on every profile read.
        self.assertEqual(self.authed(token, "auth/me").json()["state"], "returning_user")

        # Activity without preferences also yields the returning state.
        other = self.register(email="reader-only@example.com")["token"]
        added = self.authed(other, "users/me/history", "post", {"isbn": "0004"})
        self.assertEqual(added.status_code, 200, added.text)
        self.assertEqual(self.authed(other, "auth/me").json()["state"], "returning_user")

    def test_blank_preferences_are_rejected_not_silently_saved(self):
        token = self.register(email="blank@example.com")["token"]
        response = self.authed(token, "users/me/preferences", "put",
                               {"author": "  ", "title_contains": ""})
        self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(response.json()["error"]["code"], "invalid_request")
        self.assertEqual(self.authed(token, "auth/me").json()["state"], "new_user")

    # ---------------------------------------------------- 9. dataset reader
    def test_verified_dataset_reader_detection_and_link_validation(self):
        token = self.register(email="linked@example.com")["token"]
        # Reader 5 exists in the fixture dataset with usable interactions.
        linked = self.authed(token, "users/me/reader-link", "post", {"reader_id": 5})
        self.assertEqual(linked.status_code, 200, linked.text)
        self.assertEqual(linked.json(), {"dataset_reader_id": 5,
                                         "state": "existing_dataset_reader"})
        profile = self.authed(token, "auth/me").json()
        self.assertEqual(profile["state"], "existing_dataset_reader")
        self.assertEqual(profile["dataset_reader_id"], 5)
        self.assertNotEqual(profile["user"]["id"], 5,
                            "The account id stays independent of the dataset reader id.")
        # The fixture history of reader 5 appears in the merged profile.
        dataset_entries = [row for row in profile["history"]
                           if row["source"] == "bookcrossing"]
        self.assertTrue(dataset_entries)
        self.assertTrue({row["isbn"] for row in dataset_entries} <= self.catalog)

        unknown = self.authed(token, "users/me/reader-link", "post", {"reader_id": 999})
        self.assertEqual(unknown.status_code, 404, unknown.text)
        self.assertEqual(unknown.json()["error"]["code"], "unknown_reader")
        # Reader 8 has a profile row but no usable interactions.
        unusable = self.authed(token, "users/me/reader-link", "post", {"reader_id": 8})
        self.assertEqual(unusable.status_code, 409, unusable.text)
        self.assertEqual(unusable.json()["error"]["code"], "unusable_reader")
        # Another account cannot claim the same reading history.
        rival = self.register(email="rival@example.com")["token"]
        taken = self.authed(rival, "users/me/reader-link", "post", {"reader_id": 5})
        self.assertEqual(taken.status_code, 409, taken.text)
        self.assertEqual(taken.json()["error"]["code"], "reader_linked")

    # ------------------------------------------------ 10. cold-start routing
    def test_cold_start_recommendations_for_new_and_returning_users(self):
        fresh = self.register(email="cold@example.com")["token"]
        anonymous = self.authed(fresh, "users/me/recommendations", "post", {"top_n": 5})
        self.assertEqual(anonymous.status_code, 200, anonymous.text)
        body = anonymous.json()
        self.assertEqual(body["method"], "cold_start")
        self.assertEqual(body["state"], "new_user")
        self.assertTrue(body["items"])
        self.assertTrue({item["isbn"] for item in body["items"]} <= self.catalog)
        self.assertTrue(all("score" in item for item in body["items"]))

        # Saved preferences switch the same account to knowledge-based results.
        saved = self.authed(fresh, "users/me/preferences", "put", {"author": "Ada Gray"})
        self.assertEqual(saved.status_code, 200, saved.text)
        routed = self.authed(fresh, "users/me/recommendations", "post", {"top_n": 5})
        knowledge = routed.json()
        self.assertEqual(knowledge["method"], "knowledge")
        self.assertEqual(knowledge["state"], "returning_user")
        self.assertTrue(knowledge["items"])
        self.assertTrue(all(item["author"] == "Ada Gray" for item in knowledge["items"]))
        self.assertTrue(all("preference_score" in item for item in knowledge["items"]))

    def test_routed_results_exclude_the_accounts_own_activity(self):
        token = self.register(email="exclude@example.com")["token"]
        self.authed(token, "users/me/history", "post", {"isbn": "0002"})
        self.authed(token, "users/me/ratings", "post", {"isbn": "0004", "rating": 5})
        self.authed(token, "users/me/preferences", "put", {"author": "Ada Gray"})
        body = self.authed(token, "users/me/recommendations", "post", {"top_n": 10}).json()
        returned = {item["isbn"] for item in body["items"]}
        self.assertTrue(returned)
        self.assertTrue(returned.isdisjoint({"0002", "0004"}),
                        f"Read books must be excluded, got {sorted(returned)}")

    def test_client_cannot_send_a_user_state(self):
        token = self.register(email="spoof@example.com")["token"]
        response = self.authed(token, "users/me/recommendations", "post",
                               {"state": "existing_dataset_reader", "top_n": 3})
        self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(response.json()["error"]["code"], "invalid_request")

    # ---------------------------------------------------- 11. hybrid routing
    def test_linked_reader_receives_hybrid_recommendations(self):
        token = self.register(email="hybrid@example.com")["token"]
        self.authed(token, "users/me/reader-link", "post", {"reader_id": 7})
        body = self.authed(token, "users/me/recommendations", "post", {"top_n": 5}).json()
        self.assertEqual(body["method"], "hybrid")
        self.assertEqual(body["state"], "existing_dataset_reader")
        self.assertTrue(body["items"])
        returned = {item["isbn"] for item in body["items"]}
        self.assertTrue(returned <= self.catalog)
        self.assertTrue(all("contributing" in item and "rank" in item
                            for item in body["items"]))
        # Reader 7's recorded dataset interactions are never recommended.
        dataset_history = set(self.app.state.service.history[7])
        self.assertTrue(returned.isdisjoint(dataset_history),
                        f"Dataset history must be excluded, overlap="
                        f"{sorted(returned & dataset_history)}")

    # ---------------------------------------------------- 12. history
    def test_reading_history_persists_across_sessions(self):
        token = self.register(email="history@example.com")["token"]
        first = self.authed(token, "users/me/history", "post", {"isbn": "0001"})
        self.assertEqual(first.status_code, 200, first.text)
        entry = first.json()
        self.assertEqual(entry["isbn"], "0001")
        self.assertEqual(entry["source"], "app")
        self.assertEqual(entry["title"], "The Mystery of the Old House")
        self.assertRegex(entry["added_at"], r"^\d{4}-\d{2}-\d{2}T")

        # Idempotent re-add keeps one row.
        self.authed(token, "users/me/history", "post", {"isbn": "0001"})
        unknown = self.authed(token, "users/me/history", "post", {"isbn": "ZZZZ"})
        self.assertEqual(unknown.status_code, 404, unknown.text)

        self.client.post(self.api + "auth/logout", headers=bearer(token))
        fresh_login = self.post("auth/login", {"email": "history@example.com",
                                               "password": "correct horse"}).json()
        profile = self.authed(fresh_login["token"], "auth/me").json()
        history_isbns = [row["isbn"] for row in profile["history"]]
        self.assertEqual(history_isbns.count("0001"), 1)
        self.assertEqual(history_isbns, ["0001"])

    # ---------------------------------------------------- 13. ratings
    def test_application_rating_persists_and_updates(self):
        token = self.register(email="rating@example.com")["token"]
        saved = self.authed(token, "users/me/ratings", "post", {"isbn": "0005", "rating": 5})
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["rating"], 5)
        self.assertEqual(saved.json()["title"], "Garden Cooking")

        # Re-rating updates instead of duplicating; history gains the book.
        self.authed(token, "users/me/ratings", "post", {"isbn": "0005", "rating": 4})
        profile = self.authed(token, "auth/me").json()
        self.assertEqual([row["rating"] for row in profile["ratings"] if row["isbn"] == "0005"],
                         [4])
        history_row = next(row for row in profile["history"] if row["isbn"] == "0005")
        self.assertEqual(history_row["rating"], 4)
        self.assertEqual(history_row["source"], "app")

        for bad in ({"isbn": "0005", "rating": 11}, {"isbn": "0005", "rating": 0},
                    {"isbn": "0005", "rating": "9"}, {"isbn": "ZZZZ", "rating": 5}):
            with self.subTest(bad=bad):
                response = self.authed(token, "users/me/ratings", "post", bad)
                self.assertIn(response.status_code, (404, 422), response.text)

    # ---------------------------------------------------- misc. contracts
    def test_account_password_is_stored_only_as_a_derivation(self):
        self.register(email="hash@example.com", password="correct horse")
        row = self.app.state.accounts.store.user_by_email("hash@example.com")
        self.assertTrue(row["password_hash"].startswith("pbkdf2_sha256$"))
        self.assertNotIn("correct horse", row["password_hash"])
        from src.api.store import verify_password
        self.assertTrue(verify_password("correct horse", row["password_hash"]))
        self.assertFalse(verify_password("wrong pass", row["password_hash"]))


if __name__ == "__main__":
    unittest.main()
