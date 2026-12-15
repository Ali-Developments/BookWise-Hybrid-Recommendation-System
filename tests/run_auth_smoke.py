"""Live account and cold-start smoke against the real processed dataset.

Starts Uvicorn on an ephemeral loopback port with a temporary account
database, then walks the complete PART 7 flow end to end: registration,
duplicate email, login, invalid password, protected routes, user-state
detection, cold-start and hybrid recommendation routing, reading-history
and rating persistence, reader linking, and logout. The three original
serving endpoints are exercised afterwards to prove they remain operational.
"""

from pathlib import Path
import os
import socket
import sys
import tempfile
from threading import Thread
from time import monotonic, sleep
import time

import httpx
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Isolate account storage from the repository database for this run.
_WORKDIR = tempfile.mkdtemp(prefix="bookwise-auth-smoke-")
os.environ["BOOK_CROSSING_ACCOUNT_DB"] = str(Path(_WORKDIR) / "accounts.db")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

from src.api.config import Settings
from src.api.main import create_app


def main():
    # Portable: run with the project's Python environment (any venv/interpreter is fine).
    # Avoid hardcoded machine-specific paths; just ensure we're running from this repo.
    assert (ROOT / "src" / "api" / "main.py").exists()
    app = create_app()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        start = monotonic()
        thread.start()
        try:
            deadline = start + 240
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(.1)
            assert server.started, "Uvicorn did not start within the smoke-test budget."
            print(f"Server ready in {monotonic() - start:.2f} s on loopback.")
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30,
                              trust_env=False) as client:
                api = "/api/v1"
                email = f"smoke-{int(time.time())}@example.com"
                password = "correct horse"

                def call(method, path, payload=None, token=None):
                    headers = {"Authorization": f"Bearer {token}"} if token else None
                    return client.request(method, f"{api}{path}", json=payload,
                                          headers=headers)

                # ---------------------------------------------------- 1/2. register
                registered = call("POST", "/auth/register", {
                    "full_name": "Smoke Reader", "email": email, "password": password,
                })
                assert registered.status_code == 201, registered.text
                token = registered.json()["token"]
                account = registered.json()["user"]
                assert account["email"] == email and account["id"] >= 1
                print("Registered:", account)

                duplicate = call("POST", "/auth/register", {
                    "full_name": "Twin", "email": email.upper(), "password": password,
                })
                assert duplicate.status_code == 409, duplicate.text
                assert duplicate.json()["error"]["code"] == "email_taken"
                print("Duplicate email:", duplicate.status_code, duplicate.json())

                # ---------------------------------------------------- 3/4. login
                signed_in = call("POST", "/auth/login",
                                 {"email": email, "password": password})
                assert signed_in.status_code == 200, signed_in.text
                token = signed_in.json()["token"]
                wrong = call("POST", "/auth/login",
                             {"email": email, "password": "wrong password"})
                assert wrong.status_code == 401, wrong.text
                assert wrong.json()["error"]["code"] == "invalid_credentials"
                print("Login ok; invalid password:", wrong.status_code)

                # ---------------------------------------------------- 6. protected
                anonymous = client.get(f"{api}/auth/me")
                assert anonymous.status_code == 401, anonymous.text
                print("Protected without token:", anonymous.status_code)

                # ---------------------------------------------------- 7. new user
                profile = call("GET", "/auth/me", token=token).json()
                assert profile["state"] == "new_user", profile
                assert profile["dataset_reader_id"] is None and profile["history"] == []
                print("New user state:", profile["state"])

                # --------------------------------------- 10. cold-start routing
                saved = call("PUT", "/users/me/preferences",
                             {"author": "Agatha Christie"}, token=token)
                assert saved.status_code == 200, saved.text
                assert saved.json()["state"] == "returning_user"
                cold = call("POST", "/users/me/recommendations",
                            {"top_n": 5}, token=token)
                assert cold.status_code == 200, cold.text
                cold_body = cold.json()
                assert cold_body["method"] == "knowledge", cold_body
                assert cold_body["items"], cold_body
                assert all(row["author"] == "Agatha Christie" for row in cold_body["items"])
                assert {row["isbn"] for row in cold_body["items"]} <= app.state.service.isbns
                print("Cold-start method:", cold_body["method"],
                      [row["isbn"] for row in cold_body["items"]])

                # ---------------------------------------------- 12/13. activity
                added = call("POST", "/users/me/history",
                             {"isbn": "0002005018"}, token=token)
                assert added.status_code == 200, added.text
                rated = call("POST", "/users/me/ratings",
                             {"isbn": "0060973129", "rating": 4}, token=token)
                assert rated.status_code == 200, rated.text
                assert rated.json()["rating"] == 4
                profile = call("GET", "/auth/me", token=token).json()
                assert [row["isbn"] for row in profile["history"]] != []
                assert {row["isbn"] for row in profile["history"]} >= {
                    "0002005018", "0060973129"}
                assert any(row["isbn"] == "0060973129" and row["rating"] == 4
                           for row in profile["ratings"])
                assert profile["state"] == "returning_user"
                print("History entries:", [row["isbn"] for row in profile["history"]])

                # ------------------------------------------- 9. verified reader
                # Reader 8 has usable explicit and implicit history in the export.
                linked = call("POST", "/users/me/reader-link", {"reader_id": 8},
                              token=token)
                assert linked.status_code == 200, linked.text
                assert linked.json() == {"dataset_reader_id": 8,
                                         "state": "existing_dataset_reader"}
                profile = call("GET", "/auth/me", token=token).json()
                assert profile["state"] == "existing_dataset_reader"
                assert profile["user"]["id"] != 8
                dataset_entries = [row for row in profile["history"]
                                   if row["source"] == "bookcrossing"]
                assert dataset_entries, "Linked dataset history must appear."
                print("Linked reader 8; dataset history rows:", len(dataset_entries))

                # ------------------------------------------- 11. hybrid routing
                hybrid = call("POST", "/users/me/recommendations", {"top_n": 5},
                              token=token)
                assert hybrid.status_code == 200, hybrid.text
                hybrid_body = hybrid.json()
                assert hybrid_body["method"] == "hybrid", hybrid_body
                returned = {row["isbn"] for row in hybrid_body["items"]}
                assert returned and returned <= app.state.service.isbns
                app_read = {"0002005018", "0060973129"}
                assert returned.isdisjoint(app_read), returned & app_read
                assert returned.isdisjoint(app.state.service.history[8])
                print("Hybrid method:", hybrid_body["method"], sorted(returned))

                # ------------------------------------------- 5. logout + relogin
                out = call("POST", "/auth/logout", token=token)
                assert out.status_code == 200, out.text
                dead = call("GET", "/auth/me", token=token)
                assert dead.status_code == 401, dead.text
                again = call("POST", "/auth/login",
                             {"email": email, "password": password})
                assert again.status_code == 200, again.text
                token = again.json()["token"]
                assert call("GET", "/auth/me", token=token).status_code == 200
                print("Logout invalidated the session; re-login restored it.")

                # ------------------------------------------- 14. existing routes
                warm = client.post(f"{api}/recommendations/hybrid",
                                   json={"user_id": 8, "top_n": 3})
                assert warm.status_code == 200 and warm.json()["items"]
                knowledge = client.post(
                    f"{api}/recommendations/knowledge-based",
                    json={"constraints": {"author": "Agatha Christie"}, "top_n": 3})
                assert knowledge.status_code == 200 and knowledge.json()["items"]
                prediction = client.post(f"{api}/predictions/rating",
                                         json={"user_id": 8, "isbn": "0002005018"})
                assert prediction.status_code == 200
                assert 1 <= prediction.json()["rating"] <= 10
                ready = client.get("/health/ready")
                assert ready.status_code == 200 and ready.json() == {"status": "ready"}
                print("Original endpoints still operational:",
                      warm.status_code, knowledge.status_code, prediction.status_code)

                # -------------------------------------------- storage hygiene
                db_bytes = Path(Settings.from_environment().database_path).read_bytes()
                assert password.encode() not in db_bytes
                assert again.json()["token"].encode() not in db_bytes
                print("No plaintext password or raw session token on disk.")
            print("AUTH SMOKE PASSED")
        finally:
            server.should_exit = True
            thread.join(timeout=30)
            assert not thread.is_alive(), "Uvicorn did not shut down."


if __name__ == "__main__":
    main()
