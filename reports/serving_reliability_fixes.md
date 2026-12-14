# Targeted serving reliability remediation

The source fixes below were already present in the working tree at Phase 10 intake. Recovery verified them directly and carried them into the API. The source and test changes are still uncommitted.

| Original failure | Cause and correction | Reproduced result |
| --- | --- | --- |
| Concurrent seed queries interfered | `content_based.py` shared its accumulator and profile between calls. Each query now allocates its own array, retaining the fitted sparse index. | The original forced overlap returned `0002, 0003` for query `0001`, identical to its serial result. The peer query returned `0005, 0002`. An additional profile-overlap regression passed. |
| Out-of-catalog provider candidates escaped | `hybrid.py` coerced provider keys and did not consistently check membership. The authoritative catalog now gates generation, fusion inputs, fill and final assembly. | A provider ranking `OUTSIDE` above `0001` returned only `0001`. Collaborative, factorization, content, popularity, and malformed payload cases passed. |
| Only the first source's seen items were excluded | The scoring profile also served as the global exclusion set. The engine now combines available component histories, persisted demographic history and caller-supplied `seen_isbns` separately from the weights. | The first source knew `A` and the second knew `B`. Only `C` was returned. Zero-valued touches and attempted fallback reintroduction were covered by regressions. |

Standalone hybrids with interaction-only components must receive a catalog via the `catalog` constructor argument. Without a catalog authority the engine returns an empty list. The API supplies the full authoritative catalog and all persisted interactions for each reader. An external engine caller can pass a tuple of exact ISBN strings as `seen_isbns` for additional history. These identifiers are exclusions without preference weights.

The full content and hybrid modules passed 64 tests, including eight regressions focused on these findings. The full Phase 10 suite passed 142 tests. The 12 HTTP fixture tests and the real-data Uvicorn smoke passed, including controlled concurrent calls and persisted explicit/implicit exclusions. [Original audit](final_independent_audit.md) · [Backend evidence](10_backend_development.md)

The tests verify controlled overlap and result integrity. They do not measure public-service concurrency limits or tail latency.
