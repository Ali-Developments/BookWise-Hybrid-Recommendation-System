# BookWise — Phase 1 Current Status (Local Verification)

**Date:** 2026-12-15 (local)  
**Workspace:** `D:\NINU\NINU_5\NINU_5_1\Intelligent Recommendation system\Project\cloud_recommendation_pro\cloud_recommendation_pro` (git repo, branch `master`, HEAD `254f9a7c46a612f8106939d72f39cec114004f7f`)  
**Scope:** Phase 1 understanding/verification/local testing only. No source code, data, DB, Docker images, cloud resources, or git history were modified. Temporary isolated smoke DBs were created under `%TEMP%` only (`bookwise_phase1_*smoke.db`) and removed by the smoke scripts/overwritten; no project DB was used.

## Evidence sources (source-of-truth order)
- **Assignment PDF (academic requirements):** `D:\NINU\NINU_5\NINU_5_1\Intelligent Recommendation system\BookWise-Hybrid-Recommendation-System-master\BookWise-Hybrid-Recommendation-System-master\Recommendation System & cloud Project.pdf` (1 page, extracted via `pypdf`). A copy-name was not present in the project root; this same-named PDF was used.
- **Current local code/runtime/docs:** `README.md`, `PROJECT_PROGRESS.md`, `src/`, `frontend/`, `tests/`, `docker-compose.yml`, `Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, `.env.example`, `.dockerignore`, `reports/`.
- **Technical reference (older snapshot, not authoritative over code):** `BOOKWISE_COMPLETE_TECHNICAL_DOCUMENTATION.pdf` / `.md` (root). Also `reports/final_independent_audit.md`, `reports/project_handover_status.md`.

## Assignment PDF requirements (extracted)
- Team hybrid recommendation web app, domain choice (books OK), public dataset (Book-Crossing used).
- Users register, browse, rate items (1–5 stars) and get personalized recommendations.
- Five approaches: demographic, knowledge-based, content-based, collaborative filtering, matrix factorization; justify where each fits.
- Hybrid strategy: combine approaches (switching and/or weighting) and handle cold start for new users and new items.
- Docker & deployment: containerized with Docker, deploy on Linux server (Ubuntu VM); Dockerfiles + Docker Compose; containerize web app and required services; run with `docker compose up -d --build` and be accessible on configured host port; public accessibility optional; must document prerequisites, build/start/stop, env vars/config, exposed ports/URLs, persistence/storage, common troubleshooting.
- Project must run as complete web app (not only notebooks); focus on correctness/integration/deployment. Deliverables include repo, report, 12-min video, live Dockerized demo.

## Commands executed (evidence)
- `python -B -m unittest discover -s tests -v` (system Python, Anaconda) → **Ran 161 tests in 5.551s, OK** (exit code 0; console showed a PowerShell NativeCommandError wrapper but unittest summary was `OK`).
- `cd frontend; npm run typecheck` → pass.
- `cd frontend; npm run build` → pass (`tsc --noEmit && vite build`, Vite built, `dist/` produced).
- Live backend smoke (real processed data, isolated temp DB): patched-copy run of `tests/run_backend_smoke.py` bypassing hardcoded `.venv` prefix assertion (Phase 1 evidence only; no source file changed) → passed. Key evidence: `System information: {'catalog_size': 271360, 'registered_users': 278858, 'observed_interactions': 1149780, 'models': ['knowledge_based', 'content_tfidf', 'explicit_item_cf', 'demographic', 'hybrid_rrf', 'explicit_matrix_factorization'], 'rating_prediction': True, 'hybrid_strategy': 'rrf'}`; hybrid for user 8 returned 5 unseen ISBNs with RRF+component explanations; knowledge filter returned Agatha Christie ISBNs; invalid request 422; rating prediction `{'user_id': 8, 'isbn': '0002005018', 'rating': 6.536913670925195, 'model': 'explicit_matrix_factorization'}` (matches documented expected value); unknown user 404.
- Live auth/routing smoke (real processed data, isolated temp DB): patched-copy run of `tests/run_auth_smoke.py` → **AUTH SMOKE PASSED**. Evidence: register/login/invalid-password/401-protected/new_user state; cold-start `method: knowledge` for saved preferences; history+rating persisted; reader 8 linked (15 dataset history rows); routed recommendations became `hybrid`; logout invalidated session; re-login restored; original endpoints still operational (200/200/200); “No plaintext password or raw session token on disk”.
- Data/manifest inspection (Python/pandas): processed rows/cols match manifest (Books 271360x11, Users 278858x4, Ratings 1149780x6); rating min/max 0/10; feedback implicit 716109 / explicit 433671; user-match true 1149780; book-match true 1031136 / false 118644 (catalog-matched interactions preserved with flag); ISBN unique in books/users keys as expected.
- Docker readiness check: `docker --version` / `docker compose version` present (Docker 28.3.2, Compose v2.39.1-desktop.1); `docker info` failed because Docker Desktop/Linux engine pipe not available (`dockerDesktopLinuxEngine: The system cannot find the file specified`). No image build/run attempted.

## 1. Project Overview
- **Status:** IMPLEMENTED (code/docs present; local verification partially executed).
- BookWise / Hybrid Book Recommendation System on Book-Crossing data. FastAPI backend (`src/api/*`) serves fitted recommenders; React+TypeScript+Vite frontend (`frontend/`) consumes `/api/v1`; Docker packaging exists.
- Key components: `src/recommenders/{demographic,knowledge_based,content_based,collaborative,matrix_factorization,hybrid}.py`, `src/api/{main,service,accounts,store,schemas,config}.py`, `frontend/src/{auth.tsx,api.ts,pages/*,components.tsx}`, `data/processed/*`, `Book Recommendation Dataset/*`, `tests/*`, `reports/*`.

## 2. Assignment Requirements Checklist
| Requirement (PDF) | Status | Evidence |
|---|---|---|
| Hybrid recommendation web app (books/domain OK) | PASS | Book-Crossing catalog/models + web UI + API. |
| Public dataset used (Book-Crossing) | PASS | `Book Recommendation Dataset/{Books,Users,Ratings}.csv`; manifest/raw hashes in `data/processed/export_manifest.json`. |
| Users register | PASS | `/api/v1/auth/register` in `src/api/main.py`; `tests/test_accounts.py`; auth smoke registered user. |
| Users browse | PARTIAL | UI supports onboarding/preferences, recommendations, history, profile; no catalog browse/search/list endpoint or browse page found (`rg` no browse/search route). Recommendation/history flows are usable but not a general catalog browse screen. |
| Users rate items (1–5 stars) | FAIL (contract mismatch) | Assignment states 1–5 stars. Implementation uses 1–10 rating: `AppRatingRequest.rating` `ge=1 le=10` (`src/api/schemas.py`), `POST /users/me/ratings` description “Persist a 1–10 rating…” (`src/api/main.py`), frontend `History.tsx` input `min=1 max=10` and displays `n / 10`, account store validates 1..10 (`src/api/store.py`). Existing real-data smoke stores rating 8. |
| Users get personalized recommendations | PASS | Routed recommendations endpoint + UI; smokes show knowledge/hybrid/cold-start routing. |
| 5 approaches: demographic | PASS | `src/recommenders/demographic.py`; registered in service/models. |
| 5 approaches: knowledge-based | PASS | `src/recommenders/knowledge_based.py`; endpoint/UI/preferences flow. |
| 5 approaches: content-based | PASS | `src/recommenders/content_based.py`; used in hybrid/seed scenarios. |
| 5 approaches: collaborative filtering | PASS | `src/recommenders/collaborative.py`; explicit item-CF in service. |
| 5 approaches: matrix factorization | PASS | `src/recommenders/matrix_factorization.py`; explicit MF used for prediction and hybrid component. |
| Hybrid strategy (switching and/or weighting) | PASS (with nuance) | `src/recommenders/hybrid.py` + service uses `HybridConfig()` default RRF; system info reports `hybrid_rrf` / `rrf`; smoke explanations show “Fused by rrf…”. This is rank-fusion (RRF), not numeric weighted-score averaging; PDF allows weighting/switching—RRF is a defensible fusion but should be described precisely in report. |
| Cold start for new users and new items | PASS (implemented) | New-user/no-usable-profile path returns `cold_start`/knowledge based on state (`src/api/accounts.py`); demographic/anonymous/popularity fallbacks in hybrid; seed/item path (`query_isbn`) uses content (`S7_new_book`); content cold-start method exists. Real smoke: new user + preferences -> knowledge; no-preference path covered by tests. |
| Dockerized, Dockerfiles + Compose | PASS (artifacts present) | `Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `.dockerignore`, `frontend/nginx.conf`, `.env.example`. |
| Runs with `docker compose up -d --build` / accessible on configured host port | BLOCKED (not executed) | Compose configured (`8080` web, `8010` API defaults). Docker daemon not running in this session (`docker info` failed); no build/run performed. |
| Deployment docs (prereqs/start/stop/env/ports/persistence/troubleshooting) | PASS | README Docker section (ports/URLs/start/stop/persistence/troubleshooting) and `reports/12_docker_deployment.md`. |
| Complete web app (not notebooks only) | PASS | Backend+frontend+Docker present; notebooks/reports also present. |

## 3. Dataset Verification
- **Status:** PASS (for existing processed/raw files checked; no regeneration).
- **Raw files present:** `Book Recommendation Dataset/Books.csv` (73,293,635), `Ratings.csv` (22,633,892), `Users.csv` (11,017,438) + images (non-data).
- **Processed files present:** `data/processed/books_clean.csv` (78,159,644), `users_clean.csv` (11,908,681), `ratings_clean.csv` (45,748,187), `export_manifest.json` (2,957). README notes raw/processed CSVs may be local/untracked; files are present in workspace.
- **Manifest:** `exported_at_utc=2026-12-13T20:33:58.966185+00:00`; tables Books/Users/Ratings; expected columns/dtypes listed; source/output SHA256 recorded.
- **Observed counts/schema (pandas):** Books 271,360 rows, 11 cols, ISBN unique, no dup. Users 278,858 rows, 4 cols, age missing 110,762 / age_clean missing 112,010. Ratings 1,149,780 rows, 6 cols, rating min/max 0–10.
- **Rating scale/semantics:** explicit ratings 1–10 (433,671) and implicit 0 (716,109) per `Feedback-Type`; matches Book-Crossing semantics. All rows user-matched true; 1,031,136 book-matched true, 118,644 book-matched false (retained with flag). ISBN duplicates in ratings are expected (809,224 duplicate ISBN occurrences across interactions) — not a key violation.
- **Schema compatibility:** backend loader validates required columns/dtypes against export contract (`src/api/service.py` uses manifest/processed loader); smoke startup succeeded on real data.

## 4. Model / Recommendation Status
- **Status:** IMPLEMENTED / LOCALLY VERIFIED (smoke + tests).
- Demographic: implemented (`src/recommenders/demographic.py`), included in system models.
- Knowledge-based: implemented (`src/recommenders/knowledge_based.py`), endpoint `/api/v1/recommendations/knowledge-based`, used for preference cold-start routing.
- Content-based: implemented (`src/recommenders/content_based.py`), used by hybrid and new-book/seed scenarios.
- Collaborative filtering: implemented (`src/recommenders/collaborative.py`), explicit item-CF model loaded.
- Matrix factorization: implemented (`src/recommenders/matrix_factorization.py`), explicit MF loaded; rating prediction works.
- Hybrid: implemented (`src/recommenders/hybrid.py`), exposed via `/api/v1/recommendations/hybrid` and account-routed `/api/v1/users/me/recommendations`.
- Switching/weighting evidence: server-side state routing (`AccountService.recommend` chooses hybrid/knowledge/cold_start) + RRF fusion in hybrid (`hybrid_rrf`). Explanations show contributing sources/ranks.
- Cold start: new/returning without usable reader link gets knowledge or popularity cold-start; linked reader gets hybrid; seed ISBN supported by hybrid request contract. Tests/smokes cover these paths.

## 5. Backend Status
- **Status:** PASS (local smoke) / IMPLEMENTED.
- FastAPI app (`src/api/main.py`) with lifespan loading models and account store; health endpoints `/health`, `/health/ready`.
- Auth/account endpoints: register/login/logout/me/preferences/reader-link/history/ratings/me recommendations.
- Recommendation endpoints: hybrid, knowledge-based, rating prediction, system info.
- Real-data smoke passed: startup ready, docs/openapi (15 paths reported by smoke), hybrid/knowledge/prediction responses correct, invalid request 422, unknown user 404, history exclusion evidenced.
- Auth smoke passed end-to-end including duplicate email 409, invalid password 401, protected-route 401, logout invalidation, re-login restore.
- Note: `tests/run_backend_smoke.py` and `tests/run_auth_smoke.py` contain a hardcoded `.venv` prefix assertion; project `.venv/Scripts/python.exe` is broken on this machine (points to missing `C:\Users\TECH FAZ\...\Python311\python.exe`). Smoke was rerun via an unmodified-source patched temp copy using system Python; this is an environment/test-harness fragility, not a product-code failure.

## 6. Frontend Status
- **Status:** PASS (build/typecheck) / PARTIAL (runtime E2E not browser-driven here).
- React+TS+Vite app in `frontend/`; routes: `/`, `/login`, `/signup`, `/dashboard`, `/onboarding`, `/recommend`, `/history`, `/profile` (`frontend/src/App.tsx`).
- Auth context/guards in `frontend/src/auth.tsx`; typed API client in `frontend/src/api.ts`.
- Recommendation page calls `/users/me/recommendations`; onboarding saves preferences; history posts rating/history; profile supports linking reader.
- UI rating input is 1–10 (`frontend/src/pages/History.tsx`) and labels “Rating (1-10)” — matches backend but conflicts with assignment 1–5.
- No dedicated catalog browsing/search page; recommendations and history are present.
- `npm run typecheck` and `npm run build` passed.

## 7. Database / Auth Status
- **Status:** PASS (local smoke/tests).
- SQLite store (`src/api/store.py`) with users/sessions/preferences/history/ratings; PBKDF2-SHA256 password hashing (`pbkdf2_sha256$...`), random salt, SHA-256 session token digest, expiry handling.
- App account IDs are separate from Book-Crossing dataset reader IDs; reader linking verifies dataset reader existence/usability.
- Isolated temp DB used for smokes; no existing project DB modified.
- Auth smoke confirmed no plaintext password/raw session token on disk.

## 8. Docker / Deployment Status
- **Status:** BLOCKED for runtime verification; IMPLEMENTED for artifacts.
- Files present: `Dockerfile` (python:3.11-slim, non-root `bookwise`, healthcheck, uvicorn), `frontend/Dockerfile` (Node build + Nginx), `docker-compose.yml` (backend+frontend, `bookwise-network`, `bookwise-data` volume, health-gated depends_on), `frontend/nginx.conf` (SPA + `/api` `/health` proxy), `.env.example`, `.dockerignore`s.
- Persistence design: account DB at `/var/lib/bookwise/bookwise.db` on named volume, separate from baked `/app/data`.
- Docker CLI/Compose installed (`28.3.2` / `v2.39.1-desktop.1`) but **Docker daemon unavailable** (`docker info` failed). Could not run `docker compose config` against daemon-dependent checks beyond static inspection or `docker compose up --build`. No images built.
- Prior project report (`reports/12_docker_deployment.md`) claims Docker verification passed earlier; this session could not re-verify because daemon was unavailable.

## 9. Testing / Verification Status
- **Status:** PASS for executed checks; PARTIAL overall.
- Unit/integration tests: **161 passed** (`python -B -m unittest discover -s tests -v`).
- Frontend checks: typecheck pass, production build pass.
- Real-data smokes: backend smoke pass, auth smoke pass (isolated temp DBs).
- Data audit script (`tests/run_data_audit.py`) not re-run end-to-end in this pass; manifest/schema/row counts manually inspected.
- Playwright/browser E2E: **not run**. Python `playwright` 1.52.0 is installed; local Playwright browser binaries appear present under `%LOCALAPPDATA%\ms-playwright` (`chromium_headless_shell-*` present), but no Playwright test execution was performed. Node Playwright tests require project setup/runner (`npm run test:e2e` exists) and a running app; not executed.
- Docker verification script (`tests/run_docker_verification.py`) not run (Docker daemon unavailable).

## 10. Issues / Risks
| Severity | Status | Issue | Evidence |
|---|---|---|---|
| High | FAIL | Rating scale mismatch vs assignment. Assignment requires rating items 1–5 stars; app uses 1–10 ratings end-to-end. | PDF: “rate items (1–5 stars)”. Code: `src/api/schemas.py` `Rating = Field(ge=1, le=10)`, `AppRatingRequest` 1–10; `src/api/main.py` “Persist a 1–10 rating…”; `frontend/src/pages/History.tsx` `min=1 max=10`, “Rating (1-10)”; store validates 1..10. |
| Medium | PARTIAL | “Browse” requirement is only partially met. No general catalog browse/search/list UI or endpoint; users can discover via recommendations/onboarding/history but not browse catalog directly. | No browse/search routes in `src/api/main.py`; frontend routes/pages have no catalog browser. |
| Medium | BLOCKED | Docker runtime not re-verified in this environment. | `docker info` failed (Docker Desktop engine pipe missing); no `compose up/build` run. |
| Low | PARTIAL | Local `.venv` is broken/machine-specific; smoke scripts hardcode `.venv` assertion. | `.venv\Scripts\python.exe` fails with missing `C:\Users\TECH FAZ\...\Python311\python.exe`; `run_backend_smoke.py`/`run_auth_smoke.py` assert venv prefix. System Python works. |
| Low | PARTIAL | Hybrid “weighting” wording needs precise report language. | Implementation uses RRF rank fusion (`hybrid_rrf`) and scenario switching; not numeric score weighting. Acceptable if justified, but report must be explicit. |
| Info | PARTIAL | Raw/processed CSVs and venv are not tracked by git (expected) but required locally. | `.gitignore` ignores `/data/raw/*`, `/data/processed/*` except manifest; files are present locally. |
| Info | PASS | Previous audit fixes appear present. | `reports/serving_reliability_fixes.md` and current smoke/tests pass; no regression observed in checked flows. |

## 11. Safe Next Actions
1. **Fix rating-scale contract before final submission (code decision required, not done in Phase 1):** align product/report to assignment 1–5 stars (or get explicit instructor allowance). If changing code, update schema/store/API docs/frontend labels/validation/tests and migration behavior for stored 1–10 ratings.
2. **Clarify/implement “browse” minimum:** add a simple catalog browse/search endpoint and UI page (read-only) or document how existing UI satisfies “browse” per instructor expectation.
3. **Re-run Docker verification on a machine with Docker daemon running:** `docker compose config`, `docker compose up -d --build`, `docker compose ps`, `python -B tests/run_docker_verification.py all` / persistence flow per README.
4. **Run browser E2E (optional but useful):** start backend/frontend, run `npm run test:e2e` in `frontend/` (Playwright browsers appear installed; confirm).
5. **Stabilize local env:** repair/recreate `.venv` to match repo Python 3.11 and remove/soften hardcoded venv assertions in smoke scripts (or document usage).
6. **Prepare report/demo evidence:** explicitly justify 5-method placement and hybrid switching+RRF (fusion) wording; include cold-start new-user/new-item scenarios and Docker run commands.

## 12. Final Verdict
- **Is the current project complete apart from cloud deployment?** **No (minor but mandatory academic mismatch).** Core web app/recommenders/auth/Docker artifacts are largely implemented, but the assignment’s “rate items (1–5 stars)” requirement is not met (system uses 1–10), and “browse” is only partially evidenced.
- **Have the previous audit issues been resolved?** **Mostly yes, based on available evidence.** The serving-reliability fixes documented in `reports/serving_reliability_fixes.md` align with passing current tests/smokes (161 tests OK, backend/auth smokes pass, no observed exclusion/catalog regression). A full historical audit rerun was not performed.
- **Does the complete application work locally?** **Mostly yes for verified flows.** Backend/frontend build and automated tests pass; real-data backend and auth smokes pass for register/login/preferences/history/rating/hybrid/knowledge/rating-prediction/logout flows. A live browser click-through was not executed in this session.
- **Are there any mandatory requirements still missing?** **Yes / at risk:** 1–5 star rating contract mismatch (mandatory per PDF). Catalog “browse” is borderline/partial depending on grading interpretation.
- **What exactly needs to be fixed before deployment?** Fix/align the 1–5 rating requirement (or document approved deviation), confirm browse requirement acceptance, rerun Docker build/up/verification on an active Docker daemon, and ensure report text precisely describes hybrid switching + RRF fusion and cold-start behavior.
- **Is the project ready for Docker verification?** **Yes for verification attempt, but BLOCKED in this environment.** Dockerfiles/compose/config/docs are present; Docker daemon was not running here, so verification must be run on a Docker-capable machine/WSL/Docker Desktop session.

