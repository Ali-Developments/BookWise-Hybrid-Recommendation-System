# Project recovery checkpoint

## Intake

Branch `master`, HEAD `254f9a7c46a612f8106939d72f39cec114004f7f` (Phase 07 matrix factorization). The index had no staged changes.

| State | Paths at intake |
| --- | --- |
| Modified tracked | `PROJECT_PROGRESS.md`, `README.md`, `reports/07_matrix_factorization.md`, `src/recommenders/content_based.py`, `tests/run_data_audit.py`, `tests/test_content_based.py` |
| Untracked | `notebooks/08_hybrid_recommendation.ipynb`, `notebooks/09_evaluation_comparison.ipynb`, `reports/08_hybrid_recommendation.md`, `reports/09_evaluation_comparison.md`, `reports/final_independent_audit.md`, `src/evaluation/comparison.py`, `src/recommenders/hybrid.py`, `tests/test_comparison.py`, `tests/test_hybrid.py` |

No FastAPI application or Streamlit source was present in the inspected workspace. No prototype files were changed. The IDE listed open tabs. Editor buffer contents and unsaved state are not available through the workspace inspection, so project files on disk were used as the inspection baseline.

Phases 01–09 already have source, tests and notebook evidence. The prior remediation is present on disk. Content profile and score scratch arrays are request-local. The hybrid filters against a catalog authority and merges known histories independently of weighted scores. The prior long notebook audit log shows a Windows Jupyter temporary-history file lock during cleanup. Check individual notebook markers before treating its nonzero exit as a model failure.

## Checkpoint after implementation

- Both existing recommender modules passed 64 tests. The eight targeted regression tests passed again. Forced overlap, rejected provider ISBNs, and secondary-source history union were verified using the current code. The previous fixes required no recommender changes.
- The FastAPI runtime and HTTP test client were installed inside `.venv`. The API implementation is under `src/api/`. `tests/test_backend.py` passed all 12 HTTP tests with real engines fitted on fixture data. `tests/run_backend_smoke.py` exercises Uvicorn over loopback with the Book-Crossing exports.
- Default notebook audit passed Phases 01–04. Fresh Phase 05–09 execution is in progress. The audit runner now disables Jupyter's temporary SQLite command history to address the earlier Windows cleanup lock without changing notebook assertions.
- New paths since intake are the four API modules, the two backend validation files, and this checkpoint. Changes to existing paths are the requirements and fresh-kernel runner. The original recommender, notebook, and dataset files have not been rewritten.

## Checkpoint after backend validation

- Uvicorn started with the real dataset and models. The loopback smoke passed all six API routes, documentation checks, exact catalog/seen-item assertions, and four concurrent requests with identical serial counterparts.
- The combined unittest suite passed 142 tests in 2.957 seconds. `pip check` passed.
- Phases 01–09 passed in separate fresh kernels. The Phase 03-B and Phase 09 metrics matched the independent audit except Phase 09 timings. The Windows temporary-history lock did not recur.
- New reports since intake include the checkpoint, `reports/serving_reliability_fixes.md` and `reports/10_backend_development.md`. Existing README, independent audit, requirements, runner, and progress tracker were updated.

## Checkpoint after Phase 10 acceptance

- The knowledge-based and rating endpoints were verified against the running server with real project data. A verifier inspected `GET /openapi.json` before issuing any request, then ran **263 checks with 0 failures**: schema agreement, 200/404/422 contracts, catalog membership, catalog-faithful metadata, hard-constraint satisfaction, non-increasing preference scores, deterministic repeats, reader-history exclusion, scale-valid predictions, and cross-endpoint consistency.
- One genuine defect was found: `exclude_isbns` entries missing from the catalog were silently accepted on both recommendation endpoints instead of returning the documented 404. The service now validates every referenced ISBN through one shared helper. Unknown `exclude_isbns` cases were added to the existing unknown-resource matrix in `tests/test_backend.py`.
- Browser CORS was missing even though the frontend contract allows calling the API directly. `BOOK_CORS_ORIGINS` now configures an allowlist (default: the local Vite dev origins) that `create_app` installs as middleware. Live preflight and simple requests were checked from allowed and disallowed origins. Two regression tests were added; the suite passes **144 tests**.

## Checkpoint after Phase 11 frontend

- The React, TypeScript, Vite and Tailwind interface in `frontend/` was completed against the existing `/api/v1` contract: typed Axios client with `VITE_API_BASE_URL` support, React Router entry, header, reader input, method and count controls, recommendation cards with explanations, rating prediction, backend status pill, and loading, error, empty and client-side validation states. The design uses a white/light background, dark navy primary, one subtle accent, and responsive layouts. No backend or algorithm files were changed for the frontend, and no Streamlit source exists to remove.
- `npm run build` (which runs `tsc --noEmit` first) passed: 102 modules, `dist/` bundle emitted. The dev server proxies `/api/v1` and `/health` to the backend.
- Browser validation against the live backend: hybrid recommendations for reader 8 returned 10 cards with real titles, authors and explanations; the knowledge-based method returned Agatha Christie matches; rating prediction returned 6.54/10 for reader 8 and `0002005018`, matching the API value 6.536913670925195; an unknown reader produced the friendly 404 message; a no-match author produced the empty state; a non-numeric reader ID was rejected client-side. No JavaScript console errors occurred.

## Checkpoint after Phase 11-B accounts and cold start

- **Architecture.** Accounts live beside the existing serving stack, not inside it. `src/api/store.py` owns a SQLite database (`data/bookwise.db`, overridable with `BOOK_CROSSING_ACCOUNT_DB`) holding `users`, `sessions`, `preferences`, `history` and `ratings` tables behind an `RLock`, with a schema version pragma and an expiry sweep for stale sessions at startup. `src/api/accounts.py` holds the use cases (register, login, logout, authenticate, profile, preferences, reader linking, history, ratings, routed recommendations). `main.py` gained a `current_user` Bearer dependency, a `ready_accounts` dependency, and nine routes; the lifespan now creates the store before loading models and closes it in a `finally` so tests and Windows file locks behave. The only change to pre-existing serving code is that `RecommendationService` retains its `books` frame read-only so account profiles can show titles and authors; `Settings` gained a `database_path` field defaulting to the repository `data/bookwise.db`. Every prior route, schema and response contract is unchanged.
- **Credential and token storage.** Passwords are never stored or logged in plaintext: each account keeps `pbkdf2_sha256$<iterations>$<salt>$<hash>` with a fresh 16-byte salt per password and 150,000 iterations (tuned against measured throughput on this machine; far above legacy costs while keeping logins responsive). Verification is constant-time via `hmac.compare_digest`. Session tokens are 32 bytes from `secrets.token_urlsafe`, stored only as a SHA-256 digest with a 30-day expiry, and presented as `Authorization: Bearer <token>`. No secret is hardcoded; nothing sensitive is derived from a fixed seed.
- **Identity separation.** An application account id is allocated by SQLite and is never a Book-Crossing reader id. Nothing at registration accepts or assigns a dataset reader id. A dataset reading history is attached only through `POST /users/me/reader-link`, which the server verifies against the loaded data: the reader must exist in `service.profiles`, must have at least one interaction matching a served catalog ISBN (`service.history ∩ service.isbns`), and must not already be linked to a different account. Violations return 404 `unknown_reader`, 409 `unusable_reader` and 409 `reader_linked`.
- **State logic.** The state is derived on the server from persisted data on every read; the client cannot supply it (an extra `state` field on a request is rejected as `invalid_request`). `existing_dataset_reader` = a stored mapping that is also usable; otherwise `returning_user` = a stored mapping or any saved preference or activity row; otherwise `new_user`. The three states are returned on `/auth/me`, `/users/me/preferences`, `/users/me/reader-link` and `/users/me/recommendations`.
- **Cold start and routing.** `POST /users/me/recommendations` selects one supported method from that state: a verified, usable linked reader receives the existing hybrid model with their mapped reader id and the account's own read ISBNs excluded; an account with saved preferences receives the existing knowledge-based model with the same exclusions; an account with neither receives the existing popularity-backed anonymous hybrid as the cold-start fallback. The response is `{method, state, items, reason}` where `method` is `hybrid`, `knowledge` or `cold_start`. Exclusions are capped at the 200 items the existing query schemas accept.
- **Database changes.** Five new tables (`users`, `sessions`, `preferences`, `history`, `ratings`), one new file `data/bookwise.db`, and three new `.gitignore` rules (`/data/*.db`, `/data/*.db-*`) so no account data can be committed. No existing table, CSV, manifest, model or export was altered.
- **API endpoints added.** `POST /api/v1/auth/register` (201), `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`, `PUT /api/v1/users/me/preferences`, `POST /api/v1/users/me/reader-link`, `POST /api/v1/users/me/history`, `POST /api/v1/users/me/ratings`, `POST /api/v1/users/me/recommendations`. OpenAPI documents 401 and 409 alongside the existing 404/422/503/500. Register, login and logout work even when models are unavailable; state-dependent routes return 503 when the recommendation service is not ready.
- **Frontend routes.** `frontend/src/auth.tsx` adds an auth context (token bootstrap via `GET /auth/me`, `ProtectedRoute`, `PublicOnlyRoute`, and a 401 interceptor that clears the session and redirects to sign-in without firing on `invalid_credentials`). Pages: `/` landing, `/signup`, `/login`, `/dashboard`, `/onboarding`, `/recommend`, `/history`, `/profile`. The five signed-in pages redirect to `/login` when signed out; `/signup` and `/login` redirect to `/dashboard` when signed in. Design stays on the established white background, dark navy primary, one subtle accent, responsive layouts, and friendly non-technical copy; normal users are never asked for a reader id (the optional link field appears only on the profile page for people who already have one).
- **Tests.** `tests/test_accounts.py` adds 17 tests covering registration and input rejection, duplicate email, login and password verification, logout, protected routes, new/returning/dataset-reader detection, link validation, cold-start and hybrid routing, read-book exclusion, history persistence across sessions, rating persistence and update, and password-storage hygiene. The suite passes **161 tests** (144 prior + 17 new). `tests/run_auth_smoke.py` starts a real Uvicorn server with a temporary account database and walks the complete flow on the real Book-Crossing exports, then re-exercises the three original endpoints; it passed, including an assertion that neither the plaintext password nor the raw session token exists in the database file. `npm run typecheck` and `npm run build` passed (111 modules). Browser verification covered sign-up → onboarding → knowledge results, dashboard state copy, routed recommendations before and after linking reader 8 (hybrid), history and rating persistence, merged app-plus-dataset history with source labels, the unknown-reader error, a bad-password error that does not log the user out of other pages, logout, protected-route redirects, and a fresh sign-in that restored the session — with no JavaScript console errors.
- **Limitations.** Application ratings and reading history are stored per account and used to exclude books already read, but they are **not** inputs to the fitted matrix-factorization or hybrid models; the rating-prediction endpoint still speaks only for dataset readers. Dataset histories carry no timestamps, so linked entries are ordered by ISBN and labelled "Added earlier" and capped at 50 rows; application entries keep real timestamps and are listed first. The account database is a single local SQLite file with no password-reset, email verification, rate limiting or account-deletion flow, and sessions are bearer tokens in browser storage rather than HttpOnly cookies — acceptable for a local academic demonstration, not for production. Reader ids can only be linked by the person who knows them; the system verifies them against the data but cannot prove who owns them.

## Closing checkpoint

All six raw and processed CSV SHA-256 digests match the export manifest. No permanent export, staging, commit or deployment occurred. HEAD is unchanged at `254f9a7`. The scope of that checkpoint ended at Phase 11-B; Phase 12 followed and is recorded in the next section. The untracked `rrequirements.txt` file with unrelated content predates this session and was left untouched.

To reproduce the current validation from the repository root, set `OPENBLAS_NUM_THREADS=1` and run `.venv/Scripts/python.exe -B -m unittest discover -s tests -v` (161 tests), then start the API as documented in the README and run `.venv/Scripts/python.exe -B tests/run_backend_smoke.py` and `.venv/Scripts/python.exe -B tests/run_auth_smoke.py`. For the frontend, run `npm run build` in `frontend/`. The backend report includes the live endpoint verification evidence and exact notebook commands.

```text
 M .gitignore
 M PROJECT_PROGRESS.md
 M README.md
 M reports/07_matrix_factorization.md
 M requirements.txt
 M src/recommenders/content_based.py
 M tests/run_data_audit.py
 M tests/test_content_based.py
?? frontend/
?? notebooks/08_hybrid_recommendation.ipynb
?? notebooks/09_evaluation_comparison.ipynb
?? reports/08_hybrid_recommendation.md
?? reports/09_evaluation_comparison.md
?? reports/10_backend_development.md
?? reports/final_independent_audit.md
?? reports/project_handover_status.md
?? reports/serving_reliability_fixes.md
?? rrequirements.txt
?? src/api/
?? src/evaluation/
?? src/recommenders/hybrid.py
?? tests/run_auth_smoke.py
?? tests/run_backend_smoke.py
?? tests/test_accounts.py
?? tests/test_backend.py
?? tests/test_comparison.py
?? tests/test_hybrid.py
```

## Checkpoint after Phase 12 (Docker and Linux deployment)

Phase 12 is complete: the validated application now runs as the Compose project `bookwise` with `bookwise-backend` (Python 3.11 + Uvicorn on internal port 8000, published as 8010 for docs/health) and `bookwise-frontend` (multi-stage Node build + Nginx on 8080), connected by `bookwise-network`. Nginx reverse-proxies `/api` and `/health` to the internal `bookwise-backend` service name, so the browser only ever talks to `http://localhost:8080` — no CORS, no internal names, no `127.0.0.1` in the production flow. The account database lives at `/var/lib/bookwise/bookwise.db` on the named volume `bookwise-data`, deliberately separate from the image-baked `/app/data` datasets; the health probe on `GET /health/ready` keeps the backend `starting` for the ~90 s model refit and only then reports ready, and the frontend starts only after `service_healthy`.

Verification executed against the live containers: `docker compose build` exit 0 (`bookwise-backend:12` 975 MB, `bookwise-frontend:12` 74.1 MB), `docker compose config --quiet` valid, both containers healthy, readiness 200 through the proxy, Swagger on 8010, 15 OpenAPI paths unchanged, all six models listed. `tests/run_docker_verification.py` sections A–D passed **58/58 unique checks** (13 infrastructure, 14 auth, 29 recommendation-state, 2 rating-prediction) in **two clean runs — 116 executions** — once against the initially deployed stack and again after full container recreation, including the exact rating prediction `6.536913670925195` and hybrid explanations that name Reciprocal Rank Fusion (the serving default; weighted-score fusion is not claimed). Persistence ran as separate invocations: **5 unique write checks** once, and **6 unique verify checks twice — after `docker compose restart backend` and after full `down`/`up` recreation — 6/6 both times with the volume retained**; that is 69 unique test cases and 133 passing executions in total, with the 58 figure covering A–D only. The deployed frontend was exercised in a browser: all pages, direct navigation, refresh with live session, login/logout/post-logout protection, recommendations with explanations, zero console errors, and every API call same-origin. Security checks found 14 PBKDF2 hashes, no plaintext password, no raw session token, no DB in the image, non-root user, and no secrets in Compose or `.env.example`. The local suite still passes **161 tests OK**. Nothing under `src/`, `frontend/src/` or `data/` was modified; no algorithm, auth flow or schema changed.

Git safety held throughout: branch `master`, HEAD `254f9a7`, index empty, no reset/clean/staging/commits. New paths since the previous checkpoint are the deployment files (`Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.env.example`, `docker/healthcheck.py`, `frontend/Dockerfile`, `frontend/nginx.conf`, `frontend/.dockerignore`, `tests/run_docker_verification.py`) and the Phase 12 report; modified paths are `README.md`, `PROJECT_PROGRESS.md` and this checkpoint.

Start/stop reference: `docker compose up -d --build` · `docker compose ps` · `docker compose logs -f backend` · `docker compose restart backend` · `docker compose down` (volume kept) · `docker compose down -v` (deletes accounts — destructive). Frontend `http://localhost:8080`, API docs `http://localhost:8010/docs`, readiness `http://localhost:8080/health/ready`. Full evidence: [Phase 12 report](12_docker_deployment.md).
