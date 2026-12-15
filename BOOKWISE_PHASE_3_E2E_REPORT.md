# BOOKWISE Phase 3 — Local Application & Browser E2E Verification

**Date:** 2026-12-15 (local)  
**Scope:** Phase 3 verification only. No Docker/cloud deploy, no billing, no dataset modification, no model retraining, no destructive DB ops, no commits/pushes.

## 1. Application startup results

| Item | Result |
|---|---|
| Backend command | `.venv\Scripts\python.exe -B -m uvicorn src.api.main:app --host 127.0.0.1 --port 8011` (with `BOOK_CROSSING_ACCOUNT_DB=<temp>\bookwise-phase3\e2e.db`, `OPENBLAS_NUM_THREADS=1`) |
| Backend startup / model init to `/health/ready=200` | **140.75 s** (real processed Book-Crossing data) |
| Health endpoints | `GET /health` and `GET /health/ready` returned `{"status":"ok"}` / `{"status":"ready"}` |
| Frontend command | `npm run dev -- --host 127.0.0.1 --port 5174` (Vite, `BOOK_API_PROXY_TARGET=http://127.0.0.1:8011`) |
| Frontend startup | Vite ready in **355 ms** (http://127.0.0.1:5174/) |
| API connectivity | Frontend proxy `/api/v1/*` and `/health/*` reached backend; browser flows succeeded (register/login/catalog/rating/recommendations). |
| App readiness | Confirmed by health check + Playwright real-browser flows. |

## 2. Local frontend and backend URLs

- Frontend (Vite dev): `http://127.0.0.1:5174/`
- Backend (uvicorn): `http://127.0.0.1:8011/`
- Backend health: `http://127.0.0.1:8011/health`, `http://127.0.0.1:8011/health/ready`
- API info: `http://127.0.0.1:8011/api/v1/system/info`

## 3. Browser test results (Playwright, Chromium headless)

**Environment:** Playwright Python 1.52.0 + Chromium Headless Shell 136.0.7103.25 (installed for this phase only).  
**Test account/storage:** disposable account(s) created during E2E; backend used isolated temp DB `C:\Users\alimo\AppData\Local\Temp\bookwise-phase3\e2e.db` (not the real `data/bookwise.db`).

| Flow | Result | Evidence |
|---|---|---|
| Landing loads | PASS | `reports/phase3/screenshots/01-landing.png` |
| Register new account | PASS | `02-signup.png`, `03-signup-filled.png`, `04-after-signup.png` |
| Onboarding/preferences (new user) | PASS (returned 10 results) | `04b-onboarding.png`, `04c-onboarding-results.png` |
| Dashboard loads | PASS | `08-dashboard.png` |
| Logout | PASS | `05-after-logout.png` |
| Invalid login | PASS (error shown) | `06-invalid-login.png` ("That email and password combination is not correct.") |
| Valid login | PASS | `07-after-login.png` |
| Protected route redirect when logged out | PASS | `25-protected-redirect.png` |
| Catalog browse (real records/covers) | PASS (12 cards visible) | `09-catalog.png` |
| Search by title | PASS ("Clara Callan") | `10-search-title.png` |
| Search by author | PASS ("Ann Beattie") | `11-search-author.png` |
| Search by ISBN | PASS (`0002005018`) | `12-search-isbn.png` |
| 5-star picker present | PASS (5 radios) | `13-catalog-five-stars-selected.png` |
| Submit 5-star rating (catalog) | PASS ("Saved 5/5") | `14-catalog-rated-5.png` |
| Submit 3-star rating (catalog) | PASS ("Saved 3/5") | `15-catalog-rated-3.png` |
| Update rating to 1 star (catalog) | PASS ("Saved 1/5") | `15b-catalog-updated-to-1.png` |
| Pagination (Next) | PASS (Page 2) | `16-catalog-page2.png` |
| History shows rated books | PASS | `17-history.png` |
| Rate via History form (1 star) | PASS after bug fix (see Issues) | `18-history-rated-1.png`, `reports/phase3/screenshots/debug-history-fixed2.png` |
| Profile shows ratings + email | PASS | `19-profile.png` |
| Recommendations page returns results | PASS (10 cards) | `20-recommendations.png`, `21-recommendations-results.png` |
| Mobile viewport (catalog/dashboard) | PASS (screenshots captured) | `23-mobile-catalog.png`, `24-mobile-dashboard.png` |
| History persists after logout/login | PASS | `26-history-after-relogin.png` |

**Automated Playwright script summary:** 21/22 PASS in the captured run; the single FAIL (`history rating saved` status message not detected) was caused by a real frontend bug (see Issues). The bug was fixed and re-verified with a focused Playwright rerun (`status: Rating saved...`, `has Rating saved: 1`, screenshot `debug-history-fixed2.png`) and frontend build/typecheck passed.

## 4. Verified user journeys

- New user: register -> onboarding preference (Agatha Christie) -> knowledge-based recommendations returned -> dashboard.
- Auth: logout -> invalid login error -> valid login -> protected `/profile` redirect when logged out -> re-login.
- Catalog: browse real catalog -> search title/author/ISBN -> paginate -> rate 5/3/1 stars from catalog cards.
- History/Profile: history shows rated books and ratings; history form rating submission works after fix; profile shows ratings and account email; data persists after logout/login.
- Recommendations: routed recommendations returned 10 items for a user with saved preferences/ratings.

## 5. Rating migration verification

**Isolated copy test (temp DB, not real `data/bookwise.db`):** created a legacy-schema ratings table (`CHECK (rating BETWEEN 1 AND 10)`) with rows `(8, 10)` plus a `(1)` row, opened via `UserStore` 4 times, and inserted a new 1–5 rating after each open.

- Before migration (legacy schema): ratings `8,10,1` with `BETWEEN 1 AND 10` constraint.
- After first open: migrated to `4,5,1` (mapping `1-2->1,3-4->2,5-6->3,7-8->4,9-10->5`) and schema became `BETWEEN 1 AND 5`.
- After repeated opens + new 5-star inserts: existing migrated values remained `4,5`; newly inserted `5` remained `5` (never remapped again). Final rows: `[(1,'0002005018',4,...),(1,'0060973129',5,...),(1,'059035342X',5,...)]`.
- **Conclusion:** migration is idempotent (runs only for legacy 1–10 schema) and new 1–5 ratings are not converted again.

**Original dataset rating scale:** unchanged. Processed dataset files SHA256/size recorded (see section 11); no dataset files modified.

**Invalid ratings (backend API):** for an authenticated user, rating `0`, `6`, `10` => HTTP 422; ratings `1,3,5` => HTTP 200 and persisted value is the submitted 1–5 value (final stored rating for ISBN `0002005018` was `5` after update).

## 6. Recommendation functionality verification

**UI-exposed (verified):** routed `/users/me/recommendations` (used by Recommend page) returned results; onboarding preference flow returned 10 knowledge-based recommendations for a new user; post-login recommendations page returned 10 cards.

**API-verified (backend capabilities used by/behind the system):**
- `POST /api/v1/recommendations/knowledge-based` (Agatha Christie) => 200, 5 items.
- `POST /api/v1/recommendations/hybrid` anonymous => 200, scenario `S3_new_user_without_demographics`, strategy `rrf`, 5 items.
- `POST /api/v1/recommendations/hybrid` user_id=8 => 200, scenario `S1_existing_user`, strategy `rrf`, 5 items. Contributing sources observed in result: `collaborative`, `content`, `matrix_factorization` (with rank/score explanations). RRF explanation text present in UI card reason mapping / API contributions.
- `POST /api/v1/predictions/rating` (user 8, ISBN 0002005018) => 200, `rating=6.5369`, `model=explicit_matrix_factorization` (internal 1–10 model score; not a 1–5 star review).
- Cold-start/new-user routing: new account with no history/preferences => `cold_start` recommendations via `/users/me/recommendations`; after saving preference => routed recommendations returned (knowledge/preferences path).

**Not directly exposed as separate UI controls (by design):** collaborative/content/demographic/MF are not separate buttons; they are exercised through the hybrid engine and API endpoints. No UI redesign was added.

## 7. Issues discovered and fixed

| Issue | Root cause | Fix | Regression coverage |
|---|---|---|---|
| History form showed "Something went wrong" after saving a rating (API POST succeeded 200) | `History.tsx` used `event.currentTarget.reset()` after `await` calls; in React's delegated/synthetic event handling this can throw because `currentTarget` is no longer safe after the async boundary, causing the catch path to display an error even though the rating was saved. | Captured `const formEl = event.currentTarget` before awaits and called `formEl.reset()` (minimal, no behavior change). | Existing frontend typecheck/build pass; focused Playwright rerun confirmed `Rating saved` notice appears and no alert. Existing `tests/test_phase2_fixes.py` / auth smoke still cover rating API contract. |
| Mojibake/garbled UI strings (ellipsis/quotes) in a few components | Encoding corruption from earlier patching left `�?�`/replacement chars in `Recommend.tsx`, `Login.tsx`, `Signup.tsx`, `components.tsx` (and earlier in History/Profile/Dashboard). | Minimal text normalization in affected files (no layout/flow redesign). | Frontend typecheck/build pass; Playwright screenshots show normal UI text. |

No recommendation-logic, dataset, or backend contract redesign was performed.

## 8. Modified files (this phase)

- `frontend/src/pages/History.tsx` — fix async form reset bug (functional) + earlier star-display cleanup.
- `frontend/src/pages/Recommend.tsx` — mojibake/text cleanup (cosmetic).
- `frontend/src/pages/Login.tsx`, `frontend/src/pages/Signup.tsx`, `frontend/src/components.tsx` — mojibake/text cleanup (cosmetic).
- `BOOKWISE_PHASE_3_E2E_REPORT.md` — this report.
- `reports/phase3/screenshots/*` — real Playwright evidence screenshots.

(Phase 2 code changes remain uncommitted as before; this phase did not revert them.)

## 9. Automated regression results

| Check | Result |
|---|---|
| Backend unit/integration tests (`.venv\Scripts\python.exe -B -m unittest discover -s tests -v`) | **PASS** — `Ran 163 tests in 5.192s` (from Phase 2 final run; no backend code changed in Phase 3) |
| Frontend typecheck (`cd frontend; npm run typecheck`) | **PASS** |
| Frontend production build (`cd frontend; npm run build`) | **PASS** (Vite build succeeded) |
| Backend real-data smoke (`tests/run_backend_smoke.py`) | **PASS** (Phase 2 evidence; direct run, real processed data) |
| Auth smoke (`tests/run_auth_smoke.py`) | **PASS** (Phase 2 evidence; direct run, isolated temp DB) |
| Playwright E2E | **21/22 PASS** in scripted run; 1 failing assertion was due to the fixed History form bug, which was re-verified PASS after fix. |

## 10. Screenshot paths

All under `reports/phase3/screenshots/`:

- `01-landing.png`
- `02-signup.png`, `03-signup-filled.png`, `04-after-signup.png`, `04b-onboarding.png`, `04c-onboarding-results.png`
- `05-after-logout.png`, `06-invalid-login.png`, `07-after-login.png`
- `08-dashboard.png`
- `09-catalog.png`, `10-search-title.png`, `11-search-author.png`, `12-search-isbn.png`
- `13-catalog-five-stars-selected.png`, `14-catalog-rated-5.png`, `15-catalog-rated-3.png`, `15b-catalog-updated-to-1.png`
- `16-catalog-page2.png`
- `17-history.png`, `18-history-rated-1.png`
- `19-profile.png`
- `20-recommendations.png`, `21-recommendations-results.png`
- `22-onboarding.png`
- `23-mobile-catalog.png`, `24-mobile-dashboard.png`
- `25-protected-redirect.png`, `26-history-after-relogin.png`
- Debug evidence: `debug-history-fixed2.png` (post-fix history rating success)

## 11. Actual RAM, CPU, startup time, and storage measurements

**Backend (real processed data, `OPENBLAS_NUM_THREADS=1`, uvicorn on 127.0.0.1:8011):**
- Ready time (`/health/ready` 200): **140.75 s**.
- Process RSS observed (uvicorn worker process PID 35220, after ready): **~1163.4 MB RSS** (psutil). A separate short-lived sampler attached to the parent process reported ~4 MB but missed the worker RSS; the worker measurement is the relevant one.
- CPU: during initialization CPU was actively consumed (process later showed ~135s CPU time); post-init idle CPU samples were ~0% over a 5s sample window.
- Peak observed RSS (worker): **~1163 MB** (post-ready sample; initialization likely similar or briefly higher, but not fully sampled at peak).

**Dataset/storage:**
- Processed CSVs: `books_clean.csv` 78,159,644 bytes (74.54 MB), `users_clean.csv` 11,908,681 bytes (11.36 MB), `ratings_clean.csv` 45,748,187 bytes (43.63 MB) — total **~129.52 MB**.
- `data/` directory total: **~231.57 MB**.
- Repo working files excluding `.git/.venv/node_modules/.venv.broken* / __pycache__`: **~335.88 MB** (approx; includes reports/docs).

**Dataset identity (unchanged):**
- `books_clean.csv` SHA256 `46d97f2ea6a287cdddc4b8698681efdf952c7cf25d89695fdcb77bdb4dafebe7`
- `users_clean.csv` SHA256 `48cac6c1749a5d0a39bd1be8287228d5e9f5083f28392dcaa0ff26a55b330a4c`
- `ratings_clean.csv` SHA256 `23ec1eeddedbf7ac9dc97eaa1f5f36a425f1e2d7b5c325f18e612e1a5af192f9`

## 12. Remaining limitations

- Docker runtime/build not performed (blocked earlier by unavailable Docker daemon; out of scope this phase).
- Playwright script had 1/22 failing assertion in the initial captured run due to the now-fixed History form bug; rerun was focused (not a full rerun of the whole scripted suite) but the fix was directly verified.
- Mobile checks were screenshot/responsive smoke checks (not full device emulation suite).
- Backend RSS measurement is based on observed worker process after ready; no continuous high-frequency profiler was used during the entire init window.
- Existing local `data/bookwise.db` was not migrated in-place during this pass; migration logic was verified on an isolated legacy-schema DB copy.
- Pre-existing untracked workspace files remain untouched.

## 13. Docker readiness verdict

**Conditionally ready for Dockerization (with sizing caution).** The app runs locally end-to-end with real data, backend/health endpoints respond, frontend builds and connects via API, and core flows pass in a real browser. For container/cloud sizing, plan for at least **~1.5–2 GB RAM** for the backend worker (observed ~1.16 GB RSS after load, plus OS/Python overhead), **~250+ MB** for data files (plus image layers), and **~2–3 minutes** cold startup/model initialization time. Docker build/runtime still needs to be validated in an environment with Docker available.
