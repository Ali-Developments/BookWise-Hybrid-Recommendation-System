# BOOKWISE Phase 2 Fixes

**Date:** 2026-12-15 (local)
**Scope:** Phase 2 confirmed-fix pass only. No commits/pushes, no cloud/Docker deploy, no dataset/training/eval pipeline changes, no unrelated redesign.

## 1. Issues confirmed

| Issue | Confirmed | Evidence (before fix) |
|---|---|---|
| Rating scale mismatch (assignment requires 1-5 stars; app used 1-10) | Yes | `src/api/schemas.py` `Rating`/`AppRatingRequest` allowed 1-10; `src/api/store.py` ratings table `CHECK (rating BETWEEN 1 AND 10)`; `frontend/src/pages/History.tsx` dropdown 1-10 and displayed `/10`; `frontend/src/pages/Profile.tsx` displayed `/10`; `data/bookwise.db` contained legacy app ratings `10` and `8`. |
| Browse-books/catalog UX incomplete | Yes (partial) | No catalog browse endpoint in `src/api/main.py` and no `/catalog` page/route in frontend; existing UI only supported recommendations + manual ISBN history/rating. |
| Local Python env broken / smoke scripts machine-specific | Yes | `.venv\pyvenv.cfg` pointed to missing `C:\Users\TECH FAZ\...\Python311\python.exe`; `tests/run_backend_smoke.py` and `tests/run_auth_smoke.py` asserted `Path(sys.prefix) == ROOT/.venv`. |

## 2. Root causes

- **Rating scale:** the public API schema, SQLite schema/check constraint, frontend form/display, tests, and smoke scripts all hard-coded a 1-10 app-rating contract. Existing local `bookwise.db` persisted two ratings under the 1-10 CHECK constraint.
- **Browse:** feature not implemented (no backend pagination/search endpoint, no frontend page/navigation).
- **Env/scripts:** `.venv` was created on another machine/path; smoke scripts enforced that exact `.venv` prefix instead of a portable project-local check.

## 3. Solutions implemented

### Task 1 - 1-5 star rating system (end-to-end)
- Added app-rating constants and validation in `src/api/store.py` (`APP_RATING_MIN/MAX = 1..5`).
- Changed ratings table schema to `CHECK (rating BETWEEN 1 AND 5)` for new DBs.
- Added deterministic legacy migration in `UserStore._migrate_legacy_ratings()`:
  - detects legacy ratings table with `BETWEEN 1 AND 10`;
  - reads existing rows, rebuilds ratings table with 1-5 CHECK;
  - converts each legacy 1-10 app rating to 1-5 stars via `legacy_rating_to_stars()` = `min(5, max(1, (rating + 1)//2))` (1-2->1, 3-4->2, 5-6->3, 7-8->4, 9-10->5);
  - preserves `user_id`, `isbn`, `created_at`.
- Added store-level guard in `save_rating()` rejecting values outside 1-5.
- Updated API contracts in `src/api/schemas.py`:
  - kept dataset/internal model `Rating` as 1-10 (explicit Book-Crossing/model score scale);
  - added `AppRating = 1..5` for user-facing app ratings;
  - `AppRatingRequest.rating`, `RatingEntry.rating`, `HistoryEntry.rating` now use `AppRating`.
- Updated API descriptions in `src/api/main.py` to state: user ratings are 1-5 stars; `/predictions/rating` returns an internal 1-10 explicit-rating model estimate (not a user-facing star review).
- Updated frontend (`frontend/src/pages/History.tsx`) to a 5-star interactive picker (1-5) and 5-star display in history; updated `frontend/src/pages/Profile.tsx` to display submitted ratings as `/5` stars and label prediction as internal 1-10 model estimate.
- Updated tests/smokes for 1-5 app ratings (`tests/test_accounts.py`, `tests/run_auth_smoke.py`, new `tests/test_rating_scale.py`, new `tests/test_phase2_fixes.py`).

### Task 2 - Books catalog browsing
- Added paginated catalog endpoint: `GET /api/v1/catalog/books` (`q`, `page`, `page_size`) in `src/api/main.py`.
- Added schemas: `CatalogQuery`, `CatalogBook`, `CatalogPage`, and `cover_url` on `Book` (`src/api/schemas.py`).
- Added `RecommendationService.browse_catalog()` in `src/api/service.py` over processed catalog (`books_clean.csv` loaded at startup): casefold search by title/author/ISBN, server-side pagination, metadata/cover URL, total/total_pages.
- Added frontend catalog page `frontend/src/pages/Catalog.tsx` with search, loading/empty/error states, pagination, cover/metadata display, and per-book 1-5 star rating action that persists via existing `/users/me/ratings` and refreshes profile/history.
- Added route/nav/dashboard links (`frontend/src/App.tsx`, `frontend/src/components.tsx`, `frontend/src/pages/Dashboard.tsx`).
- Added minimal CSS for stars/catalog grid/pager (`frontend/src/style.css`).

### Task 3 - Python environment / smoke scripts
- Preserved broken env by renaming `.venv` to `.venv.broken-20261215032636`.
- Recreated `.venv` with available interpreter (`D:\Anaconda Navigator\python.exe`, Python 3.13.5) and installed `requirements.txt`.
- Made smoke scripts portable by replacing hardcoded `.venv` prefix assertion with a repo-local path assertion (`ROOT/src/api/main.py` exists) in `tests/run_backend_smoke.py` and `tests/run_auth_smoke.py`.
- Added catalog smoke check to backend smoke (pagination/search on real processed data).

## 4. Files changed

- Backend: `src/api/store.py`, `src/api/schemas.py`, `src/api/main.py`, `src/api/service.py`
- Frontend: `frontend/src/api.ts`, `frontend/src/pages/History.tsx`, `frontend/src/pages/Profile.tsx`, `frontend/src/pages/Catalog.tsx` (new), `frontend/src/App.tsx`, `frontend/src/components.tsx`, `frontend/src/pages/Dashboard.tsx`, `frontend/src/style.css`
- Tests/scripts: `tests/test_accounts.py`, `tests/test_backend.py`, `tests/run_backend_smoke.py`, `tests/run_auth_smoke.py`, `tests/test_rating_scale.py` (new), `tests/test_phase2_fixes.py` (new)
- Docs/report support: `README.md` (rating text only), `BOOKWISE_PHASE_2_FIXES.md` (this report)

No dataset files, no Docker files, no model artifacts, and no training/eval code were modified.

## 5. Rating conversion approach

- **User-facing app ratings (new):** integers 1-5 stars only. Enforced by Pydantic (`AppRating`), store validation, and SQLite CHECK.
- **Legacy app ratings already stored as 1-10:** migrated once on store open when legacy CHECK(1-10) is detected. Mapping: `1-2->1, 3-4->2, 5-6->3, 7-8->4, 9-10->5` (`min(5,max(1,(n+1)//2))`). This preserves ordering and converts existing local DB values `8 -> 4 stars`, `10 -> 5 stars`.
- **No double conversion:** migration runs only for legacy schema (`BETWEEN 1 AND 10`); new schema is `BETWEEN 1 AND 5`.
- **Original Book-Crossing dataset ratings unchanged:** explicit 1-10 and implicit 0 remain in processed/raw dataset semantics; no dataset files modified.
- **Model compatibility:** collaborative/demographic/MF training still use explicit dataset ratings 1-10 (`src/api/service.py` filters `Book-Rating` in 1-10). No model retraining/replacement.
- **Internal prediction score:** `/api/v1/predictions/rating` still returns the explicit MF model estimate on the dataset 1-10 scale; API/UI text labels it as an internal model estimate, not a 1-5 star review.

## 6. Catalog/browsing solution

- Backend: read-only paginated catalog endpoint over the already-loaded processed books (`books_clean.csv`), with server-side `page`/`page_size` and case-insensitive substring search across title, author, ISBN.
- Frontend: dedicated protected `/catalog` page ("Browse Books") linked from header/dashboard; supports search, pagination, metadata/cover display, loading/empty/error states, and direct 1-5 star rating.
- Integration: rating from catalog uses existing account rating endpoint (`POST /users/me/ratings`) which also records history; profile refresh keeps account/history/rating views consistent.
- Scope kept minimal: no new DB tech, no new recommendation model, no full-catalog dump.

## 7. API changes

- **Changed contract:** `POST /api/v1/users/me/ratings` now accepts `rating` as integer 1-5 (was 1-10). Responses returning app ratings (`ratings[].rating`, `history[].rating`) are 1-5.
- **Clarified contract:** `POST /api/v1/predictions/rating` remains 1-10 internal MF model score; description updated.
- **New endpoint:** `GET /api/v1/catalog/books?q=&page=&page_size=` -> `CatalogPage` (`items`, `page`, `page_size`, `total`, `total_pages`, `query`).
- **Schema additions:** `CatalogBook.cover_url/publisher/publication_year`; `Book.cover_url` optional.

## 8. Python environment repair result

- Broken `.venv` preserved as `.venv.broken-20261215032636` (not deleted).
- New `.venv` created and functional (`Python 3.13.5`, pip install succeeded, app imports OK).
- Smoke scripts are portable (no hardcoded machine-specific interpreter path). They still start uvicorn and use isolated temp DBs via env var.
- Note: README mentions Python 3.11.9 for notebooks; available local interpreter used for repair was Anaconda Python 3.13.5. All required Phase 2 checks passed on this interpreter.

## 9. Test results

| Check | Result | Evidence |
|---|---|---|
| New rating migration/store tests (red then green) | PASS (after fix) | Initial: `test_store_migrates_legacy_1_to_10_ratings_to_1_to_5_stars` FAIL (`8/10/9/2` not converted), `test_new_store_accepts_only_1_to_5_star_ratings` ERROR (`WinError 32` temp cleanup because connection not closed). After fix: `Ran 2 tests ... OK`. |
| Full backend/unit test suite | PASS | `.venv\Scripts\python.exe -B -m unittest discover -s tests -v` -> `Ran 163 tests in 5.192s OK`. |
| Frontend typecheck | PASS | `cd frontend; npm run typecheck` exit 0. |
| Frontend production build | PASS | `cd frontend; npm run build` exit 0 (`vite built`, `dist/assets/index-n9LA7GDU.js 352.55 kB`). |

## 10. Smoke test results

| Smoke | Result | Evidence |
|---|---|---|
| Real-data backend smoke (`tests/run_backend_smoke.py`) | PASS | Server ready (loopback, real processed data). `System information` includes all 5 model families + `explicit_matrix_factorization`, `rating_prediction: True`, `hybrid_strategy: rrf`, `catalog_size: 271360`. Hybrid/knowledge returned results; invalid knowledge -> 422. Rating prediction (internal 1-10): `{'user_id': 8, 'isbn': '0002005018', 'rating': 6.536913670925195, 'model': 'explicit_matrix_factorization'}`. Catalog browse: `total: 271360`, search hits for `Clara Callan`: `3`. Unknown prediction reader -> 404. |
| Real-data auth/persistence smoke (`tests/run_auth_smoke.py`) | PASS | Register/login/invalid password/401 protected/new_user state/cold-start knowledge routing/history+rating (1-5) persistence/verified reader link 8/hybrid routing/logout/re-login/original endpoints operational. Final line: `No plaintext password or raw session token on disk.` `AUTH SMOKE PASSED`. |

Smoke scripts were run directly (no temporary patched copies) using the repaired `.venv` interpreter.

## 11. Remaining limitations

- Docker runtime verification not run (Docker daemon unavailable in this environment earlier; not part of Phase 2 code fixes).
- Browser E2E (Playwright) not executed in this pass; frontend was verified by typecheck + production build and backend flows by real-data smokes/API tests.
- The real local `data/bookwise.db` was not opened/migrated during this pass; migration runs on next `UserStore` open (e.g., backend startup). Migration is deterministic and preserves existing rows/ids/timestamps/ISBNs, but it does rewrite the ratings table schema/data values.
- New `.venv` uses Python 3.13.5 (available) rather than README's stated Python 3.11.9; dependencies installed and required checks passed.
- Pre-existing untracked workspace files remain untouched (`BOOKWISE_COMPLETE_TECHNICAL_DOCUMENTATION.*`, `Book Recommendation Dataset/`, `tmp_*`, moved `.venv.broken-*`).

## 12. Readiness for browser E2E testing

**Ready for local browser E2E/manual UI verification** with these commands:

```powershell
# backend (repo root)
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000

# frontend (second terminal)
cd frontend
npm run dev
```

Focus E2E checks: register/login; Browse Books search/pagination; submit 1-5 star rating from catalog and from history; confirm rating appears as stars in History/Profile; confirm recommendations still load; confirm model-score preview labels 1-10 as internal estimate.
