# Phase 10 backend development

## Architecture and model lifecycle

| File | Responsibility |
| --- | --- |
| `src/api/config.py` | Resolve the processed catalog directory, optional MF configuration, and the CORS origin allowlist. |
| `src/api/schemas.py` | Validate and document request bodies and type-check responses. |
| `src/api/service.py` | Load the verified export schema, fit the existing models, enforce serving invariants, and orchestrate queries. |
| `src/api/main.py` | Manage the app lifespan, HTTP routes, readiness, and sanitized errors. |

FastAPI creates one serving snapshot per worker in its lifespan. The processed tables are read once per startup. The snapshot uses the existing explicit collaborative model, explicit MF, demographics, TF-IDF, knowledge rules and hybrid RRF. The implicit models are outside this serving configuration. Persisted zero-valued touches are included in the seen-item index. Production serving fits on eligible observed rows from the export. Its estimates are distinct from the held-out results in the Phase 07 and 09 reports. See [FastAPI lifespan documentation](https://fastapi.tiangolo.com/advanced/events/).

The hybrid receives the exact authoritative catalog and all recorded ISBNs for a reader, together with optional caller exclusions. The response boundary checks the catalog, exclusions and duplicates a second time without reordering results. Both recommendation endpoints use the persisted seen-item index. Fitted models are reused across synchronous FastAPI worker-thread requests. Profiles and history indexes are read-only lookups. Content scores and query vectors are request-local. The production service does not refit or reload data inside a request.

## Endpoints and contracts

| Method and route | Successful response |
| --- | --- |
| GET `/health` | Process liveness. |
| GET `/health/ready` | Model snapshot is available. |
| POST `/api/v1/recommendations/hybrid` | Ranked catalog items with explanations, contributions and fallback metadata. Includes scenario and strategy. |
| POST `/api/v1/recommendations/knowledge-based` | Catalog items satisfying required constraints and ranked by stated preferences. |
| POST `/api/v1/predictions/rating` | The existing explicit MF estimate on the 1–10 scale for a supported reader–book pair. |
| GET `/api/v1/system/info` | Observed catalog, population and interaction counts with the currently loaded models. |

Request bodies forbid unknown fields. User IDs are positive integers, ISBNs remain exact strings, and list size is 1–50. Explicit history contains 1–10 ratings. A hybrid ISBN seed and a knowledge constraint object cannot be combined in the same request. Impossible constraints and exhausted candidates return HTTP 200 with an empty list and `reason: "no_candidates"`. Unsupported ratings, unknown users and unknown referenced ISBNs return 404. Schema or request conflicts return 422, an unavailable snapshot or disabled rating model returns 503, and unexpected failures return 500. The API logs internal exceptions on the server and omits raw exception details and provider diagnostics from responses.

## Start and test

From the repository root in PowerShell, install the pinned requirements in the existing Python 3.11.9 virtual environment if missing.

```powershell
.venv/Scripts/python.exe -m pip install -r requirements.txt
$env:OPENBLAS_NUM_THREADS = '1'
.venv/Scripts/python.exe -B -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

Check `http://127.0.0.1:8000/health/ready`, `/docs` and `/openapi.json`. The optional `BOOK_CROSSING_PROCESSED_DIR` setting selects a different manifest directory. Set `BOOK_CROSSING_ENABLE_MF=0` before startup to skip explicit MF and disable rating prediction. Use the default `1` for the full endpoint smoke test. `BOOK_CORS_ORIGINS` overrides the browser origin allowlist (comma-separated `http(s)` origins; default `http://127.0.0.1:5173,http://localhost:5173`).

```powershell
.venv/Scripts/python.exe -B -m pip check
.venv/Scripts/python.exe -B -m unittest discover -s tests -v
.venv/Scripts/python.exe -B tests/run_backend_smoke.py
$env:PYTHONIOENCODING = 'utf-8'
.venv/Scripts/python.exe -B tests/run_data_audit.py
.venv/Scripts/python.exe -B tests/run_data_audit.py --phase 5 --phase 6 --phase 7 --phase 8 --phase 9
```

## Observed validation

- All 12 HTTP fixture tests passed. They cover startup, one-time loading, status and system routes, real fitted recommendation and rating calls, invalid and missing resources, empty lists, hard constraints, membership and history filtering, forced concurrent overlap, sanitized errors and OpenAPI.
- Actual Uvicorn loopback smoke passed. Startup took 85.69 s on this run. The service registered 271,360 catalog ISBNs, 278,858 users and 1,149,780 interactions. The known reader request and seed request each returned the same items under concurrent and serial execution. Reader 8's recommendations contained only catalog ISBNs and excluded every recorded touch and rating. The Agatha Christie query returned three matching books. The explicit estimator returned 6.536913670925195 for reader 8 and ISBN `0002005018`.
- The 64 content/hybrid tests and the eight targeted serving regressions passed. The previous recommender fixes were reused. The notebook audit now disables IPython command history after an earlier Windows SQLite cleanup lock.
- The full suite passed 142 tests in 2.957 seconds and `pip check` found no broken requirements. Phases 01–09 passed in fresh project kernels. The Phase 03-B and Phase 09 payloads reproduced the independent audit values, excluding Phase 09 timings. All six CSV hashes still match the manifest and no permanent export was run.

### Phase 10 acceptance (live endpoint verification)

- A dedicated verifier inspected `GET /openapi.json` first and confirmed the published request schemas: knowledge-based takes `constraints`, `user_id`, `exclude_isbns` and `top_n`, and rating takes `user_id` and `isbn`. It then issued realistic requests against the running server on the real export. **263 checks passed, 0 failed** across five payload families per endpoint: required constraints, year windows, preference ranking, known-reader exclusions and title phrases.
- Verified behavior: every returned ISBN belongs to the 271,360-row catalog; titles, authors, publishers and years equal the catalog values; hard constraints hold on every row; preference scores are non-increasing; results are byte-identical on repeat; a supplied reader's history never appears; reader 8's rating prediction repeated at 6.536913670925195 within scale for every pair tried; `health/ready`, `system/info` and the hybrid endpoint stayed consistent throughout.
- **Defect found and fixed.** `exclude_isbns` entries that are not in the catalog were silently ignored instead of returning 404, contradicting the documented contract ("unknown referenced ISBNs return 404"). The gap affected both `recommendations/hybrid` and `recommendations/knowledge-based`; `history` ISBNs were already validated. The service now validates every referenced ISBN against the loaded catalog through one shared helper. Regression coverage: the unknown-user matrix in `tests/test_backend.py` includes unknown `exclude_isbns` on both routes.
- **CORS added and verified.** The frontend contract allows `VITE_API_BASE_URL` to point straight at this server, which is cross-origin, but the app had no CORS policy. `Settings` now resolves an allowlist from `BOOK_CORS_ORIGINS` (default: the two Vite dev origins) and `create_app` installs `CORSMiddleware`. Live verification: preflight from `http://127.0.0.1:5173` returned `access-control-allow-origin` with `GET, POST, OPTIONS`; `http://evil.example` received no allow header; same-origin requests stay untouched. Two regression tests cover the policy and the environment parsing, bringing the suite to **144 tests, OK**.

## Operational limits

The service is validated on loopback and has no authentication, authorization, rate limits, or user write APIs. Browser access is restricted to an origin allowlist (`BOOK_CORS_ORIGINS`, defaulting to the local Vite dev servers); that is not an authentication mechanism. A reader ID selects a dataset profile and does not prove identity. Do not expose these personalized endpoints publicly without an access-control and operational plan. Startup includes training and creates a snapshot per worker, so use one worker for the local demonstration. This milestone did not measure tail latency or high-concurrency throughput. A serving failure returns a sanitized error. The underlying hybrid's already documented provider degradation and configurable-weight limitations still apply outside the fixed API configuration.
