"""Functional verification of the Dockerized BookWise stack.

Run from the repository root once ``docker compose up -d --build`` has finished:

    .venv/Scripts/python.exe -B tests/run_docker_verification.py all
    .venv/Scripts/python.exe -B tests/run_docker_verification.py create
    # restart (or recreate) the backend container, then:
    .venv/Scripts/python.exe -B tests/run_docker_verification.py verify-persist

All requests go to the published container ports: application traffic through
the Nginx frontend origin (``http://localhost:8080``), which proves the
same-origin API proxy, and OpenAPI/docs directly against the backend port.
Nothing is mocked; every check prints PASS or FAIL with the observed value and
the process exits non-zero if any check fails.
"""

from __future__ import annotations

import argparse
import os
import sys
import time

import httpx

WEB = os.environ.get("BOOKWISE_WEB_URL", "http://localhost:8080").rstrip("/")
BACKEND = os.environ.get("BOOKWISE_API_URL", "http://localhost:8010").rstrip("/")
API = "/api/v1"

REQUIRED_ENDPOINTS = {
    "/health": {"get"},
    "/health/ready": {"get"},
    f"{API}/auth/register": {"post"},
    f"{API}/auth/login": {"post"},
    f"{API}/auth/logout": {"post"},
    f"{API}/auth/me": {"get"},
    f"{API}/users/me/preferences": {"put"},
    f"{API}/users/me/reader-link": {"post"},
    f"{API}/users/me/history": {"post"},
    f"{API}/users/me/ratings": {"post"},
    f"{API}/users/me/recommendations": {"post"},
    f"{API}/recommendations/hybrid": {"post"},
    f"{API}/recommendations/knowledge-based": {"post"},
    f"{API}/predictions/rating": {"post"},
    f"{API}/catalog/books": {"get"},
    f"{API}/system/info": {"get"},
}

# The previously validated rating prediction; Docker must not change it.
EXPECTED_RATING = 6.536913670925195

# Fixed credentials make the suite repeatable against the same persistent
# database: registration then reports "already exists" and the account keeps
# its saved state between runs. Nothing is ever deleted from the database.
SUITE_EMAIL = "docker-suite@example.com"
SUITE_PASSWORD = "correct horse docker"
PERSIST_EMAIL = "docker-persist@example.com"
PERSIST_PASSWORD = "correct horse docker"

passed = 0
failed = 0


def check(label: str, condition: bool, detail: str = "") -> bool:
    global passed, failed
    if condition:
        passed += 1
        print(f"PASS  {label}" + (f"  [{detail}]" if detail else ""))
    else:
        failed += 1
        print(f"FAIL  {label}  ::  {detail}")
    return condition


def error_code(response: httpx.Response) -> str:
    try:
        return response.json().get("error", {}).get("code", "")
    except Exception:
        return ""


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def wait_ready(timeout: int = 300) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            response = httpx.get(f"{WEB}/health/ready", timeout=5)
            if response.status_code == 200:
                return True
        except Exception:
            pass
        time.sleep(3)
    return False


# --------------------------------------------------------------- infrastructure
def infrastructure(client: httpx.Client) -> None:
    print("\n--- A. infrastructure ---")
    check("backend readiness via the frontend proxy returns 200",
          client.get("/health/ready").status_code == 200,
          client.get("/health/ready").text[:60])
    check("backend liveness returns 200",
          client.get("/health").status_code == 200, client.get("/health").text[:60])

    root = client.get("/")
    check("frontend serves the application shell", root.status_code == 200
          and 'id="root"' in root.text, f"{root.status_code}")

    for route in ("/signup", "/login", "/dashboard", "/onboarding",
                  "/catalog", "/recommend", "/history", "/profile"):
        response = client.get(route)
        check(f"SPA fallback for {route}",
              response.status_code == 200 and 'id="root"' in response.text,
              f"{response.status_code}")

    direct = httpx.get(f"{BACKEND}/docs", timeout=10)
    check("backend Swagger UI on its own port", direct.status_code == 200
          and "Swagger UI" in direct.text, f"{direct.status_code}")
    schema = httpx.get(f"{BACKEND}/openapi.json", timeout=10).json()
    paths = schema.get("paths", {})
    missing_endpoints = []
    for path, methods in REQUIRED_ENDPOINTS.items():
        documented = {m.lower() for m in paths.get(path, {}).keys()}
        for method in methods:
            if method not in documented:
                missing_endpoints.append(f"{method.upper()} {path}")
    check("OpenAPI documents all required endpoints and HTTP methods",
          not missing_endpoints,
          f"{len(paths)} paths documented" if not missing_endpoints else f"missing: {missing_endpoints}")

    info = client.get(f"{API}/system/info")
    check("system info reports the loaded models", info.status_code == 200
          and "hybrid_rrf" in info.json().get("models", []),
          str(info.json().get("models")))


# ---------------------------------------------------------------- authentication
def register(client: httpx.Client, email: str, password: str, name: str = "Docker Tester"):
    return client.post(f"{API}/auth/register", json={
        "full_name": name, "email": email, "password": password,
    })


def login(client: httpx.Client, email: str, password: str):
    return client.post(f"{API}/auth/login", json={"email": email, "password": password})


def authentication(client: httpx.Client) -> tuple[str, str]:
    print("\n--- B. authentication ---")
    stamp = int(time.time())
    password = SUITE_PASSWORD

    # The suite account already exists after the first run against this
    # database, so both outcomes are accepted and reported honestly.
    created = register(client, SUITE_EMAIL, password, "Docker Suite")
    fresh_run = created.status_code == 201
    check("registration returns 201 with a session token"
          if fresh_run else "suite account already exists from an earlier run",
          fresh_run or (created.status_code == 409
                        and error_code(created) == "email_taken"),
          created.text[:160])
    if not fresh_run:
        print("      (the database already holds this account; nothing is reset)")

    # A brand-new account is created each run to observe the new-user state.
    fresh_email = f"docker-fresh-{stamp}@example.com"
    fresh = register(client, fresh_email, password, "Fresh Reader")
    check("a new registration returns 201", fresh.status_code == 201,
          fresh.text[:160])
    fresh_token = fresh.json().get("token", "")
    fresh_user = fresh.json().get("user", {})
    check("account id is an application id, not a dataset reader id",
          fresh_user.get("id", 0) >= 1, f"id={fresh_user.get('id')}")
    profile = client.get(f"{API}/auth/me", headers=bearer(fresh_token))
    check("new account reports state new_user with no linked reader",
          profile.status_code == 200 and profile.json()["state"] == "new_user"
          and profile.json()["dataset_reader_id"] is None
          and profile.json()["history"] == [],
          profile.text[:160])

    duplicate = register(client, SUITE_EMAIL.upper(), "another password")
    check("duplicate email rejected case-insensitively with 409 email_taken",
          duplicate.status_code == 409 and error_code(duplicate) == "email_taken",
          duplicate.text[:160])

    good = login(client, SUITE_EMAIL, password)
    check("login returns 200 and a fresh token", good.status_code == 200
          and "token" in good.json(), good.text[:120])
    token = good.json().get("token", "")

    wrong = login(client, SUITE_EMAIL, "wrong password")
    check("incorrect password rejected with 401 invalid_credentials",
          wrong.status_code == 401 and error_code(wrong) == "invalid_credentials",
          wrong.text[:160])

    unknown = login(client, "nobody@example.com", password)
    check("unknown email gives the same 401 as a bad password",
          unknown.status_code == 401 and error_code(unknown) == "invalid_credentials",
          unknown.text[:160])

    anonymous = client.get(f"{API}/auth/me")
    check("protected endpoint without a token returns 401 not_authenticated",
          anonymous.status_code == 401 and error_code(anonymous) == "not_authenticated",
          anonymous.text[:160])

    garbage = client.get(f"{API}/auth/me", headers=bearer("not-a-real-token"))
    check("protected endpoint with an invalid token returns 401",
          garbage.status_code == 401 and error_code(garbage) == "not_authenticated",
          garbage.text[:160])

    anonymous_write = client.post(f"{API}/users/me/recommendations", json={"top_n": 3})
    check("state-routed endpoint without a token returns 401",
          anonymous_write.status_code == 401, anonymous_write.text[:120])

    out = client.post(f"{API}/auth/logout", headers=bearer(token))
    check("logout returns 200", out.status_code == 200, out.text[:80])
    after = client.get(f"{API}/auth/me", headers=bearer(token))
    check("protected endpoint after logout returns 401",
          after.status_code == 401 and error_code(after) == "not_authenticated",
          after.text[:160])

    again = login(client, SUITE_EMAIL, password)
    check("re-login restores access", again.status_code == 200
          and client.get(f"{API}/auth/me",
                         headers=bearer(again.json()["token"])).status_code == 200,
          again.text[:120])
    return SUITE_EMAIL, password


# ------------------------------------------------------- recommendation architecture
def pick_reader(client: httpx.Client, token: str) -> int | None:
    """Return the dataset reader this account uses for hybrid recommendations.

    Candidates are ordered by how much explicit in-catalog history they have
    (measured from the processed export), because those are the readers the
    collaborative and matrix-factorisation models actually know. Readers
    already linked to a different account return 409, and unreadable or
    unknown readers are skipped, which keeps the suite repeatable against a
    database that is never reset. If this account already carries a link it
    is reused as-is.
    """
    profile = client.get(f"{API}/auth/me", headers=bearer(token)).json()
    existing = profile.get("dataset_reader_id")
    if existing is not None:
        return existing
    preferred = (8, 17, 14, 26, 39, 16, 19, 22, 32, 9, 12, 10)
    candidates = list(preferred) + [i for i in range(1, 41) if i not in preferred]
    for reader_id in candidates:
        response = client.post(f"{API}/users/me/reader-link",
                               json={"reader_id": reader_id},
                               headers=bearer(token))
        if response.status_code == 200:
            return reader_id
    return None


def recommendations(client: httpx.Client, email: str, password: str) -> None:
    print("\n--- C. recommendation architecture ---")
    token = login(client, email, password).json()["token"]

    # 2.2 no user information -> popularity fallback.
    # A brand-new account has no preferences, no history and no linked reader.
    cold_token = register(client, f"docker-cold-{int(time.time())}@example.com",
                          password, "Cold Reader").json()["token"]
    cold = client.post(f"{API}/users/me/recommendations", json={"top_n": 5},
                       headers=bearer(cold_token)).json()
    check("new account without information uses the popularity fallback",
          cold["method"] == "cold_start", cold["method"])
    check("popularity fallback returns candidate books", len(cold["items"]) > 0,
          f"{len(cold['items'])} items")
    check("popularity fallback explains itself",
          all(item.get("explanation") for item in cold["items"]),
          cold["items"][0].get("explanation", "")[:80] if cold["items"] else "")
    check("the popularity fallback needs no dataset reader id",
          cold["method"] == "cold_start" and len(cold["items"]) > 0,
          "request carried only top_n")

    anonymous = client.post(f"{API}/recommendations/hybrid", json={"top_n": 5}).json()
    anonymous_sources = [
        sorted({c["source"] for c in item.get("contributing", [])})
        for item in anonymous["items"]
    ]
    rank_one = anonymous["items"][0] if anonymous["items"] else {}
    check("anonymous hybrid ranks a popularity-sourced book first",
          any(c["source"] == "popularity" for c in rank_one.get("contributing", []))
          and "popularity" in rank_one.get("explanation", "").lower(),
          rank_one.get("explanation", "")[:90])
    check("popularity contributes somewhere in the anonymous pool",
          any("popularity" in sources for sources in anonymous_sources),
          str(anonymous_sources))
    check("anonymous hybrid selects scenario S3 (no information)",
          anonymous["scenario"] == "S3_new_user_without_demographics",
          anonymous["scenario"])

    # 2.1 new user with onboarding preferences -> knowledge-based.
    # A fresh account is used so the journey starts from a clean new_user
    # state even when this suite has already run against this database.
    pref_token = register(client, f"docker-pref-{int(time.time())}@example.com",
                          password, "Preference Reader").json()["token"]
    saved = client.put(f"{API}/users/me/preferences",
                       json={"author": "Agatha Christie"}, headers=bearer(pref_token))
    check("saving preferences moves the account to returning_user",
          saved.status_code == 200 and saved.json()["state"] == "returning_user",
          saved.text[:160])
    knowledge = client.post(f"{API}/users/me/recommendations", json={"top_n": 5},
                            headers=bearer(pref_token)).json()
    check("returning user with preferences uses knowledge-based matching",
          knowledge["method"] == "knowledge", knowledge["method"])
    check("knowledge results honour the saved author",
          len(knowledge["items"]) > 0 and all(
              item["author"] == "Agatha Christie" for item in knowledge["items"]),
          str([item.get("author") for item in knowledge["items"]][:3]))
    isbns = [item["isbn"] for item in knowledge["items"]]
    check("no duplicate ISBNs in knowledge results", len(set(isbns)) == len(isbns),
          str(isbns))

    empty = client.post(f"{API}/recommendations/knowledge-based",
                        json={"constraints": {"author": "Zzz No Such Author Zzz"},
                              "top_n": 5}).json()
    check("impossible preference returns an explicit empty state",
          empty["items"] == [] and empty["reason"] == "no_candidates",
          str(empty))

    # demographics are supported by the API, so verify the switching scenario
    demographic = client.post(f"{API}/recommendations/hybrid",
                              json={"age": 25, "location": "london, england",
                                    "top_n": 5}).json()
    check("demographic inputs select scenario S2 (switching by available data)",
          demographic["scenario"] == "S2_new_user_demographics",
          demographic["scenario"])
    check("demographic scenario still returns candidate books",
          len(demographic["items"]) > 0, f"{len(demographic['items'])} items")

    # 2.4 new / low-interaction books -> content-based metadata matching
    seeded = client.post(f"{API}/recommendations/hybrid",
                         json={"query_isbn": "0002005018", "top_n": 5}).json()
    check("a book seed returns content-based candidates", len(seeded["items"]) > 0,
          f"{len(seeded['items'])} items")
    contributors = {source["source"] for item in seeded["items"]
                    for source in item.get("contributing", [])}
    check("content (metadata) signals contribute to the seeded request",
          "content" in contributors, str(sorted(contributors)))

    knowledge_meta = client.post(
        f"{API}/recommendations/knowledge-based",
        json={"constraints": {"title_contains": "Murder"}, "top_n": 5}).json()
    check("title metadata matching returns candidates",
          len(knowledge_meta["items"]) > 0,
          str([item["title"] for item in knowledge_meta["items"]][:3]))

    # 2.3 existing user with a usable reading history -> hybrid with RRF fusion
    reader_id = pick_reader(client, token)
    check("a verified dataset reader links to the account", reader_id is not None,
          f"reader_id={reader_id}")
    if reader_id is None:
        return
    linked_state = client.get(f"{API}/auth/me", headers=bearer(token)).json()
    check("linked account reports state existing_dataset_reader",
          linked_state["state"] == "existing_dataset_reader", linked_state["state"])
    hybrid = client.post(f"{API}/users/me/recommendations", json={"top_n": 5},
                         headers=bearer(token)).json()
    check("existing user uses the hybrid recommendation", hybrid["method"] == "hybrid",
          hybrid["method"])
    check("hybrid items are fused with reciprocal rank fusion",
          all("rrf" in item["explanation"].lower() for item in hybrid["items"]),
          hybrid["items"][0]["explanation"][:90] if hybrid["items"] else "")
    hybrid_isbns = [item["isbn"] for item in hybrid["items"]]
    check("no duplicate ISBNs in hybrid results",
          len(set(hybrid_isbns)) == len(hybrid_isbns), str(hybrid_isbns))

    profile = client.get(f"{API}/auth/me", headers=bearer(token)).json()
    read = {row["isbn"] for row in profile["history"]}
    check("books already read (app and linked history) are excluded",
          read.isdisjoint(hybrid_isbns),
          f"overlap={sorted(read & set(hybrid_isbns))}")

    # The account-level scenario depends on how much history the linked reader
    # has: a rich reader becomes S1, a thin one becomes S6 ("a user id was
    # supplied but no component knows it"). Neither is a new-user scenario.
    linked_direct = client.post(f"{API}/recommendations/hybrid",
                                json={"user_id": reader_id, "top_n": 5}).json()
    check("linked reader is routed as an existing user, never a new-user scenario",
          linked_direct["scenario"] in {"S1_existing_user",
                                        "S6_incomplete_information"},
          linked_direct["scenario"])

    # Reader 8 carries the validated history, so the existing-user path is
    # proven deterministically here (no account linkage is required).
    known = client.post(f"{API}/recommendations/hybrid",
                        json={"user_id": 8, "top_n": 5}).json()
    check("a reader known to the models selects scenario S1 (existing user)",
          known["scenario"] == "S1_existing_user", known["scenario"])
    check("existing-user hybrid returns fused candidates", len(known["items"]) > 0,
          f"{len(known['items'])} items")
    known_sources = {
        c["source"]
        for item in known.get("items", [])
        for c in item.get("contributing", [])
    }
    check("collaborative and matrix_factorization contribute for existing reader 8",
          "collaborative" in known_sources and "matrix_factorization" in known_sources,
          str(sorted(known_sources)))

    # exclusion contract: known exclusions apply, unknown ISBNs are rejected
    if known["items"]:
        excluded = known["items"][0]["isbn"]
        reduced = client.post(f"{API}/recommendations/hybrid",
                              json={"user_id": 8, "top_n": 5,
                                    "exclude_isbns": [excluded]}).json()
        check("an excluded ISBN is not recommended again",
              excluded not in {item["isbn"] for item in reduced["items"]},
              f"excluded={excluded}")
    unknown_exclude = client.post(f"{API}/recommendations/hybrid",
                                  json={"user_id": 8, "exclude_isbns": ["ZZZZ"]})
    check("an unknown excluded ISBN returns 404 unknown_isbn",
          unknown_exclude.status_code == 404
          and error_code(unknown_exclude) == "unknown_isbn",
          unknown_exclude.text[:160])

    # returned ISBNs really are catalog members (404 unknown_isbn would fail)
    sample = hybrid["items"][:3]
    catalog_ok = True
    detail = ""
    for item in sample:
        probe = client.post(f"{API}/predictions/rating",
                            json={"user_id": reader_id, "isbn": item["isbn"]})
        if error_code(probe) == "unknown_isbn":
            catalog_ok = False
            detail = item["isbn"]
            break
    check("recommended ISBNs exist in the served catalog", catalog_ok, detail)


# ---------------------------------------------------------- catalog & 1-5 ratings
def catalog_and_ratings(client: httpx.Client, email: str, password: str) -> None:
    print("\n--- C2. catalog browsing & 1-5 star ratings ---")
    page1 = client.get(f"{API}/catalog/books", params={"page": 1, "page_size": 12})
    check("catalog page 1 returns 200 with 12 books",
          page1.status_code == 200 and len(page1.json().get("items", [])) == 12
          and page1.json().get("total") == 271360,
          f"status={page1.status_code} total={page1.json().get('total') if page1.status_code == 200 else None}")

    page2 = client.get(f"{API}/catalog/books", params={"page": 2, "page_size": 12})
    p1_isbns = {b["isbn"] for b in page1.json().get("items", [])} if page1.status_code == 200 else set()
    p2_isbns = {b["isbn"] for b in page2.json().get("items", [])} if page2.status_code == 200 else set()
    check("catalog page 2 paginates distinct items",
          page2.status_code == 200 and page2.json().get("page") == 2
          and len(p2_isbns) == 12 and p1_isbns.isdisjoint(p2_isbns),
          f"page={page2.json().get('page') if page2.status_code == 200 else None}")

    by_title = client.get(f"{API}/catalog/books", params={"q": "Clara Callan", "page": 1, "page_size": 12})
    check("catalog search by title returns Clara Callan",
          by_title.status_code == 200 and by_title.json().get("total", 0) >= 1
          and any("clara callan" in (b.get("title") or "").lower() for b in by_title.json().get("items", [])),
          f"hits={by_title.json().get('total') if by_title.status_code == 200 else None}")

    by_author = client.get(f"{API}/catalog/books", params={"q": "Ann Beattie", "page": 1, "page_size": 12})
    check("catalog search by author returns Ann Beattie",
          by_author.status_code == 200 and by_author.json().get("total", 0) >= 1
          and any("ann beattie" in (b.get("author") or "").lower() for b in by_author.json().get("items", [])),
          f"hits={by_author.json().get('total') if by_author.status_code == 200 else None}")

    by_isbn = client.get(f"{API}/catalog/books", params={"q": "0002005018", "page": 1, "page_size": 12})
    check("catalog search by ISBN returns 0002005018",
          by_isbn.status_code == 200
          and any(b.get("isbn") == "0002005018" for b in by_isbn.json().get("items", [])),
          f"hits={by_isbn.json().get('total') if by_isbn.status_code == 200 else None}")

    # 1-5 star validation & history persistence on an isolated disposable account
    rate_email = f"docker-rate-{int(time.time())}@example.com"
    rate_token = register(client, rate_email, password, "Star Rater").json()["token"]
    for bad_rating in (0, 6, 10):
        rejected = client.post(
            f"{API}/users/me/ratings",
            json={"isbn": "0002005018", "rating": bad_rating},
            headers=bearer(rate_token),
        )
        check(f"invalid rating {bad_rating} is rejected with 422",
              rejected.status_code == 422, f"status={rejected.status_code}")

    r_five = client.post(
        f"{API}/users/me/ratings",
        json={"isbn": "0002005018", "rating": 5},
        headers=bearer(rate_token),
    )
    check("valid 5-star rating returns 200",
          r_five.status_code == 200 and r_five.json().get("rating") == 5,
          r_five.text[:120])

    r_update = client.post(
        f"{API}/users/me/ratings",
        json={"isbn": "0002005018", "rating": 3},
        headers=bearer(rate_token),
    )
    check("updating rating to 3 stars returns 200",
          r_update.status_code == 200 and r_update.json().get("rating") == 3,
          r_update.text[:120])

    profile = client.get(f"{API}/auth/me", headers=bearer(rate_token)).json()
    check("1-5 star rating persists in both ratings and reading history",
          any(row["isbn"] == "0002005018" and row["rating"] == 3 for row in profile.get("ratings", []))
          and any(row["isbn"] == "0002005018" and row["rating"] == 3 for row in profile.get("history", [])),
          f"ratings={profile.get('ratings')} history_count={len(profile.get('history', []))}")


# ------------------------------------------------------------------ rating model
def rating_prediction(client: httpx.Client) -> None:
    print("\n--- D. rating prediction ---")
    response = client.post(f"{API}/predictions/rating",
                           json={"user_id": 8, "isbn": "0002005018"})
    check("rating prediction for reader 8 and 0002005018 returns 200",
          response.status_code == 200, response.text[:160])
    if response.status_code == 200:
        value = response.json()["rating"]
        check("prediction equals the previously validated value exactly",
              value == EXPECTED_RATING, repr(value))


# ------------------------------------------------------------------- persistence
def persistence_create(client: httpx.Client) -> None:
    print("\n--- E. persistence: write phase ---")
    created = register(client, PERSIST_EMAIL, PERSIST_PASSWORD, "Persistence Probe")
    if created.status_code == 409:
        print("      account already exists from an earlier run; reusing it")
    check("test account is registered (or already existed)",
          created.status_code in (201, 409), created.text[:160])
    token = login(client, PERSIST_EMAIL, PERSIST_PASSWORD).json()["token"]

    saved = client.put(f"{API}/users/me/preferences",
                       json={"author": "Agatha Christie"}, headers=bearer(token))
    check("preference saved", saved.status_code == 200, saved.text[:160])

    history = client.post(f"{API}/users/me/history", json={"isbn": "0002005018"},
                          headers=bearer(token))
    check("reading history entry saved", history.status_code == 200,
          history.text[:160])

    rating = client.post(f"{API}/users/me/ratings",
                         json={"isbn": "0060973129", "rating": 4},
                         headers=bearer(token))
    check("application rating (4 stars) saved", rating.status_code == 200, rating.text[:160])

    profile = client.get(f"{API}/auth/me", headers=bearer(token)).json()
    check("written records are visible immediately in ratings and history",
          profile["preferences"] is not None
          and any(row["isbn"] == "0002005018" for row in profile["history"])
          and any(row["isbn"] == "0060973129" and row["rating"] == 4
                  for row in profile["history"])
          and any(row["isbn"] == "0060973129" and row["rating"] == 4
                  for row in profile["ratings"]),
          f"state={profile['state']} history={len(profile['history'])} "
          f"ratings={len(profile['ratings'])}")


def persistence_verify(client: httpx.Client) -> None:
    print("\n--- E. persistence: verify phase (after restart/recreation) ---")
    signed_in = login(client, PERSIST_EMAIL, PERSIST_PASSWORD)
    check("existing credentials still authenticate", signed_in.status_code == 200,
          signed_in.text[:160])
    if signed_in.status_code != 200:
        return
    token = signed_in.json()["token"]
    profile = client.get(f"{API}/auth/me", headers=bearer(token)).json()

    check("saved preference survived the restart",
          profile["preferences"] is not None
          and profile["preferences"]["author"] == "Agatha Christie",
          str(profile["preferences"]))
    check("reading history survived the restart",
          any(row["isbn"] == "0002005018" for row in profile["history"])
          and any(row["isbn"] == "0060973129" and row["rating"] == 4
                  for row in profile["history"]),
          str([(row["isbn"], row.get("rating")) for row in profile["history"]]))
    check("application rating (4 stars) survived the restart",
          any(row["isbn"] == "0060973129" and row["rating"] == 4
              for row in profile["ratings"]),
          str([(row["isbn"], row["rating"]) for row in profile["ratings"]]))
    check("user state is still derived from the persisted data",
          profile["state"] == "returning_user", profile["state"])

    routed = client.post(f"{API}/users/me/recommendations", json={"top_n": 3},
                         headers=bearer(token)).json()
    check("recommendations still route correctly after the restart",
          routed["method"] == "knowledge" and len(routed["items"]) > 0,
          f"{routed['method']} with {len(routed['items'])} items")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("all", "create", "verify-persist"),
                        default="all", nargs="?")
    args = parser.parse_args()

    print(f"Waiting for the backend to report ready on {WEB} ...")
    if not wait_ready():
        print("FAIL  backend never became ready within 300 s")
        return 1
    print("Backend is ready.")

    with httpx.Client(base_url=WEB, timeout=30, trust_env=False) as client:
        if args.phase == "all":
            infrastructure(client)
            email, password = authentication(client)
            recommendations(client, email, password)
            catalog_and_ratings(client, email, password)
            rating_prediction(client)
        elif args.phase == "create":
            persistence_create(client)
        else:
            persistence_verify(client)

    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
