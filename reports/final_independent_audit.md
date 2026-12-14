# Final independent technical audit

> **Phase 10 follow-up.** The three original high-severity findings now have passing targeted regressions. The backend uses the exact catalog and complete exported interaction history, and its real-engine HTTP tests cover forced concurrent overlap. Sections below record the original audit conditions, evidence and readiness decision at that time. [Serving remediation](serving_reliability_fixes.md) · [Phase 10 validation](10_backend_development.md)
## 1. Executive summary

The academic pipeline is reproducible on the current Windows workspace, but the hybrid and its shared content component need fixes before they serve concurrent requests in Phase 10. Targeted probes reproduced cross-request contamination, out-of-catalog results, and incomplete history exclusion. These defects are outside the single-request path exercised by the reported accuracy benchmarks. The current data checks found no corruption or lost rows. No backend implementation was part of this audit.

## 2. Workspace integrity

At intake, HEAD was `254f9a7c46a612f8106939d72f39cec114004f7f`. The six visible commits were `254f9a7`, `f27dbef`, `10aa7c2`, `dad76ea`, `fc24ecd`, and `ac8f1bc`. Git showed no staged changes or deletions. The four tracked modifications and eight untracked files matched the handover inventory.

```text
 M PROJECT_PROGRESS.md
 M README.md
 M reports/07_matrix_factorization.md
 M tests/run_data_audit.py
?? notebooks/08_hybrid_recommendation.ipynb
?? notebooks/09_evaluation_comparison.ipynb
?? reports/08_hybrid_recommendation.md
?? reports/09_evaluation_comparison.md
?? src/evaluation/comparison.py
?? src/recommenders/hybrid.py
?? tests/test_comparison.py
?? tests/test_hybrid.py
```

Git's ignored entries were `.venv/`, `data/raw/`, the three processed CSVs, and `debug.log`. The export manifest and dictionary are tracked. The audit reviewed the README, progress tracker, requirements, ignore rules, dictionary, source modules, notebooks, tests, reports and Git diff. The current working-tree changes do not replace the Phase 01–06 implementations. Their earlier committed history remains reachable. The preservation check fingerprints current tracked and nonignored untracked files; the six ignored data CSVs are checked separately. The closing comparison verified all **42** tracked and nonignored untracked file fingerprints and all six CSV digests. HEAD was identical at closing. The only project artifact added is this authorized report.

## 3. Data integrity

| File | Bytes | Rows | Columns | SHA-256 |
| --- | ---: | ---: | ---: | --- |
| Books.csv | 73,293,635 | 271,360 | 8 | `8a406befc83452ab2dded8050dec47bccb6aa8110edb2512b62d8402f1a3d8dd` |
| Users.csv | 11,017,438 | 278,858 | 3 | `d82fe997ee9bfc455d0090b67d235694b82a9479d03e036665945ac9d30981bc` |
| Ratings.csv | 22,633,892 | 1,149,780 | 3 | `fbb819408aa8d42e7675200b26d48d66660b6e712bbd82585e5b564053d29de9` |
| books_clean.csv | 78,159,644 | 271,360 | 11 | `46d97f2ea6a287cdddc4b8698681efdf952c7cf25d89695fdcb77bdb4dafebe7` |
| users_clean.csv | 11,908,681 | 278,858 | 4 | `48cac6c1749a5d0a39bd1be8287228d5e9f5083f28392dcaa0ff26a55b330a4c` |
| ratings_clean.csv | 45,748,187 | 1,149,780 | 6 | `23ec1eeddedbf7ac9dc97eaa1f5f36a425f1e2d7b5c325f18e612e1a5af192f9` |

All six digests matched the manifest. A separate full reload verified column order and declared pandas types, and compared every original field with its processed value after reconstructing source string types. Identifier strings and leading zeros survived. Keys were present and unique for Books by ISBN, Users by user ID, and Ratings by the user–ISBN pair. Recomputed flags found 118,644 unmatched catalog ISBN interactions and zero unmatched user rows. The export preserves 433,671 explicit ratings and 716,109 implicit touches. The age/year rules independently reproduced 112,010 missing cleaned ages, 4,634 missing cleaned years and 16 year-review flags. Publisher URL alignment flags also matched. [Manifest](../data/processed/export_manifest.json) · [Dictionary](../data/DATA_DICTIONARY.md)

## 4. Automated tests

Python 3.11.9 resolved from the project environment. `pip check` reported no broken requirements. The full unittest run passed **122 of 122** in **2.374 s**, with zero failures, errors, or skips. The suite has useful exact-equality, save/load, hand-calculated similarity, split leakage, constraint, history, and fusion tests. The comparison tests cover empty/short rankings and duplicate candidates. They do not cover the full experiment or common-pair rating predictions in isolation. Independent hand calculations exercised both metric paths. Backend-relevant coverage gaps include concurrent requests, authoritative candidate membership, heterogeneous histories and provider failure.

## 5. Notebook execution

The default framework runs Phases 01–04. `--phase` explicitly selects Phases 05–09 in a separate invocation. The framework starts and shuts down a fresh `.venv` kernel for each file and checks its executable. Later-phase mode relies on in-notebook assertions and checks the processed directory listing rather than processed file contents. Independent pre/post digest checks address that distinction in this audit. Phase 02's audit used temporary export validation. The permanent-export switch was disabled.

| Phase | Code cells | Inline figures | Fresh-kernel result |
| --- | ---: | ---: | --- |
| 01 | 4 | 0 | PASS |
| 02 | 10 | 4 | PASS |
| 03 | 4 | 0 | PASS |
| 04 | 3 | 0 | PASS |
| 05 | 7 | 0 | PASS |
| 06 | 8 | 0 | PASS |
| 07 | 10 | 0 | PASS |
| 08 | 1 | 0 | PASS |
| 09 | 2 | 0 | PASS |

The separately executed Phase 03-B popularity benchmark also passed its split and regression assertions. The audit commands were run without the export switch.

```powershell
$env:PYTHONIOENCODING = 'utf-8'
$env:OPENBLAS_NUM_THREADS = '1'
.venv/Scripts/python.exe --version
.venv/Scripts/python.exe -m pip check
.venv/Scripts/python.exe -B -m unittest discover -s tests -v
.venv/Scripts/python.exe -B tests/run_popularity_benchmark.py
.venv/Scripts/python.exe -B tests/run_data_audit.py
.venv/Scripts/python.exe -B tests/run_data_audit.py --phase 5 --phase 6 --phase 7 --phase 8 --phase 9
```

## 6. Algorithmic correctness

| Phase | Finding |
| --- | --- |
| 03 and 03-B | Cohorts use separated explicit training ratings, minimum support and weighted shrinkage. User-disjoint ranking and the count-based comparator use the same scope. Existing-user interaction exclusion and cold fallback work in their native interfaces. |
| 04 | Strict normalized author/publisher filters, literal title phrases and inclusive publication bounds use the processed catalog. Missing facts do not satisfy requirements. Optional preferences rank surviving items. |
| 05 | TF-IDF feature construction uses the available catalog's metadata and combines weighted history through cosine scoring. Serial output is deterministic in the audited tests. Requests reuse writable scratch buffers and can interfere with each other. |
| 06 | Explicit similarity centers each common reader's value on the respective **item** training mean. The implementation and hand test agree, but one notebook explanation instead describes user-mean centering. Implicit cosine uses observed co-occurrences over full item support, with long histories capped during pair enumeration. Zeros are touches. |
| 07 | Explicit SGD learns rating deviations around the training mean with user and item biases and latent dot products. Regularization is charged per sampled observation, which gives more frequent users/items higher aggregate regularization than a single penalty per parameter vector. Predictions and ranking both clip to 1–10. Implicit ALS solves confidence-weighted normal equations with preference 1 for observed touches, confidence `1+alpha` for those touches, and baseline confidence 1 with preference 0 for missing pairs. Missing pairs are model background, rather than observed dislikes. Indexing and solves avoid dense user–item storage. |
| 08 | Routing, RRF/Borda/min–max fusion and popularity fill work on the tested aligned fixtures. Independent boundary probes found catalog, history and error-handling defects. |

Phase 07's explicit fit uses fixed-seed initialization and row shuffling plus stable duplicate-index accumulation. The identical-seed full-data twin assertion passed without changing its tolerance. Validation selects using the inner training carve, then the model refits the outer training pool. The historical failing implementation and generator are absent, so historical root-cause attribution remains **NOT VERIFIED**. Clipping is appropriate for bounded rating predictions. It can erase distinctions for top-K and currently invokes ISBN tie-breaking for clipped scores. The probe shows that item bias dominates, but does not establish the unique causal explanation for the ranking loss. A controlled validation-only clipped-versus-raw comparison would separate that effect.

## 7. Hybrid architecture

The engine routes by knowledge query, seed, history and profile availability. The default is equal-weight reciprocal rank fusion with `k=60`. It deduplicates by ISBN, combines ranks across active sources and breaks fused ties by source count and ascending ISBN. Weighted score mode normalizes per-source magnitudes instead of comparing raw cosine, latent or rating values. Results include catalog fields, source ranks, score, explanation, and fallback flags. Warm requests generally omit demographic evidence by design. The content and latent models remain separate predictors.

The three handover fixes passed their specific tests. A missing knowledge evaluator gives an empty constrained result; provider order survives fallback fill; and stored implicit zero becomes positive content evidence without erasing the history exclusion. An unrated seed succeeded in the Phase 08 notebook. Boundary checks separately confirmed that an unknown ISBN from a provider may escape catalog validation, secondary component history can escape exclusion, and the final fallback can propagate a provider failure. The engine uses integer reader IDs for CF/MF, whereas the real demographic lookup uses processed strings. Explicit and implicit component configurations need a clear contract for supplied history; a CF/MF hybrid has no general cross-model history-union guarantee. Dependency imports and execution succeeded with the existing environment.

## 8. Evaluation validity

Phase 09 warm tracks split eligible interaction rows per reader using seed 42 and retain at least two training rows. They fit count statistics, CF and factorization only on the training partition. The independent notebook rerun checked disjoint pairs and MF invisibility. Each track uses the same 240 sampled users, top 10, target sets and training-history exclusions. Explicit targets are ratings at least 7; implicit targets are held-out touches. Rankers share the allowed catalog, while naturally supported candidates differ. Standalone CF/MF are tested without fallback, while hybrid uses its operational fill. This compares configured systems and does not isolate the effect of fusion. The cold-reader split is user-disjoint with profile inputs only. Full catalog TF-IDF uses available static book metadata, including books without training interactions. This is a transductive catalog-availability assumption, not held-out rating leakage. No observed path uses held-out ratings for popularity, training similarities, factors, or weight selection. Test relevance and total activity affect the reporting population, so results describe target-bearing users rather than arbitrary traffic.

Verified independently against hand calculations: precision divides by fixed K; recall by distinct relevant ISBNs; binary NDCG by the ideal discounted gain at K; MAP by the smaller of K and relevant count. All are macro-averaged over the request cohort, including empty rankings. Catalog coverage divides distinct returned titles' ISBN count by the catalog size; request coverage counts nonempty results. RMSE/MAE use finite predictions for each model's available-pair metric and a common finite-prediction intersection for the shared metric. Phase 09 has **no intra-list diversity, novelty or bootstrap implementation**. Phases 05–07 report a distinct-author ratio, which is a proxy and not a pairwise intra-list distance. A Phase 07 notebook sentence promising future bootstrap intervals is not fulfilled by Phase 09. Incomplete judgments treat unobserved recommendations as zero credited relevance, potentially favoring popular titles. One seed and 240 requests per track yield descriptive point estimates without significance or confidence bounds.

Cold-user relevance was measured separately. A real unrated catalog seed retrieved metadata-based results in Phase 08, and historical catalog coverage is supported by the Phase 05 run. These establish retrieval feasibility. A cold-item relevance holdout and direct ranking metrics for knowledge requests are **NOT VERIFIED**, because the project provides no such evaluation or actual requirement labels.

## 9. Reproducibility

Phase 07 reproduced **71.04%** prediction coverage, **1.5798** RMSE, **1.2214** MAE, and **0.0257%** upper clipping across the probed candidates. The probe found **8.34%** clipping among top-ten slots, **9.286** mean distinct top-ten scores, factor contribution standard deviation **0.000756**, item-bias standard deviation **0.285646**, and **0.999167** top-100 overlap after removing factor scores. The overlap supports item-bias dominance on the audited model. Phase 03-B reproduced the global popularity NDCG@10 of **0.013388** on its separate full held-out cohort.

| Phase 09 track | Best method | Reproduced best NDCG@10 | Reproduced hybrid NDCG@10 |
| --- | --- | ---: | ---: |
| Warm explicit | Content | 0.023126 | 0.013334 |
| Warm implicit | Hybrid | 0.034451 | 0.034451 |
| Cold readers | Popularity | 0.009227 | 0.003738 |

The 900-pair shared rating slice reproduced RMSE **1.47114** for explicit MF, **1.69982** for item CF, and **1.76578** for the training mean. These figures match the existing reports at their displayed precision. Audit timings differed, as expected for separate runs. Bitwise equality outside the tested environment is not established. [Phase 07 report](07_matrix_factorization.md) · [Phase 09 report](09_evaluation_comparison.md)

## 10. Performance

| Audit-run observation | Explicit | Implicit |
| --- | ---: | ---: |
| Phase 07 MF refit | 22.0 s | 58.1 s |
| Phase 09 CF preparation | 2.92 s | 3.70 s |
| Phase 09 MF fit | 23.18 s | 56.74 s |
| Phase 09 mean warm hybrid request | 44.35 ms | 52.22 ms |

Phase 09 warm benchmarking took **225.36 s**. The cold demographic fit took **3.79 s** and cold hybrid requests averaged **20.91 ms**. Phase 07 reported index/model footprints of **41.3 MB explicit** and **52.4 MB implicit** on this rerun. The previous Phase 09 report's **238.23 s** warm time is historical. These are single-host aggregate timings; tail latency and multiuser throughput were not benchmarked.

Backend scaling concerns include O(items × factors) per MF request, catalog metadata materialized as Python records, pair enumeration that grows quadratically with capped reader history, repeated interaction item sets for supplied histories, and full knowledge result enumeration before constrained fusion. Weighted-score and Borda fusion recompute source statistics inside candidate loops. The content scorer uses shared scratch memory rather than per-request state. Index array memory excludes temporary and Python allocations.

## 11. Findings and severity

| Severity | Evidence and affected file | Consequence | Recommended correction |
| --- | --- | --- | --- |
| HIGH | Controlled two-thread probe on `src/recommenders/content_based.py` reproduced a query for `0001` changing from `0002,0003` in serial to `0005,0002` after another concurrent query. `_acc` and `_profile` are shared. | An unrelated request can change a reader's result and even defeat its scoring-time exclusions. | Isolate scratch arrays per request or serialize the whole scoring operation. Add a deterministic concurrent isolation test before exposing a shared backend instance. |
| HIGH | `src/recommenders/hybrid.py` emitted `OUTSIDE` from a provider even with a populated catalog authority. Candidate IDs are string-coerced. | A response can contain fabricated or unavailable ISBNs and missing metadata. | Apply final exact-string membership validation to all candidate and fallback sources against the authoritative catalog. Reject null and nonstring identifiers. |
| HIGH | `src/recommenders/hybrid.py` returned the secondary model's known book `B` when the first model supplied only `A`. | Real explicit/implicit or unevenly supported components may recommend an already-seen book. | Resolve an authoritative union of observed ISBNs independently of weighted scoring input and verify exclusion after fusion and fallback. |
| MEDIUM | Final popularity fill raised the controlled provider `RuntimeError` through `src/recommenders/hybrid.py`. Non-finite configured weights passed validation. | Expected partial-result degradation or finite deterministic scoring is unreliable outside happy-path providers. | Define failure policy for fill and knowledge evaluators, and require finite configuration and scores. |
| MEDIUM | `src/recommenders/hybrid.py` uses integer-only requests and exact membership against the demographic string index. | A direct lookup of string ID `1` returned ISBN `0001`; the hybrid request with integer ID `1` returned no items and reported `no_demographic_signal`. | Define one typed user ID contract with explicit component adapters and an integration test with real processed IDs. |
| MEDIUM | `src/evaluation/comparison.py` omits intra-list diversity, novelty, paired uncertainty and cold-item relevance. The test suite covers core metrics rather than the full statistical design. | Broad quality claims or differences between close models cannot be established from these measurements. | Add explicit diversity/novelty definitions, paired user bootstrap confidence intervals and a separate cold-item interaction holdout before making such claims. |
| MEDIUM | `src/recommenders/matrix_factorization.py` clips recommendation scores and reports a per-observation regularizer as a global-looking norm in the Phase 07 report. | Top-rank ties can depend on ISBN, and readers may misinterpret the optimized objective. | Document effective frequency weighting and evaluate unbounded ranking versus clipped ordering on a validation set. Retain bounded rating outputs. |
| LOW | `notebooks/06_collaborative_filtering.ipynb` describes user-mean centering in one cell, but code and hand test use item means. `notebooks/07_matrix_factorization.ipynb` anticipates bootstrap that does not exist in Phase 09. | Method labels overstate equivalence or validation. | Align descriptions with the implementation and measurements. |
| INFORMATIONAL | `reports/09_evaluation_comparison.md` describes one split on a sparsely judged dataset; dedicated knowledge relevance data and interaction timestamps are absent. | Trends describe these holdouts only. | Keep conclusions track-specific and collect stronger labels before claiming production relevance. |

No critical data-integrity failure was observed. The high findings are concrete correctness defects at the serving boundary.

## 12. Phase readiness

| Phase | Status | Basis |
| --- | --- | --- |
| 01 | PASS | Source structure and integrity reproduced. |
| 02 | PASS | Permanent export, schema, flags, raw preservation and temporary round-trip verified. |
| 03 and 03-B | PASS WITH LIMITATIONS | Demographic and count-based results rerun; sparse judgments and one split constrain conclusions. |
| 04 | PASS | Constraints and impossible queries verified in the standalone implementation. |
| 05 | NEEDS FIXES | Serial method passed; shared writable buffers corrupt concurrent results. |
| 06 | PASS WITH LIMITATIONS | Implementation tests and notebook passed; item-centering documentation needs correction. |
| 07 | PASS WITH LIMITATIONS | Factorization, exact twin-fit and reported benchmarks reproduced; clipping and explicit ranking limitations remain. |
| 08 | NEEDS FIXES | Scenario and fusion regression passed; catalog and history boundary defects reproduced. |
| 09 | PASS WITH LIMITATIONS | Existing paired metrics reproduced; confidence, diversity, novelty and cold-item relevance remain unmeasured. |

## 13. Backend readiness

**Hold Phase 10 integration of the hybrid service** until candidate membership and seen-item enforcement are authoritative and the shared scorer passes concurrent isolation tests. Resolve provider error handling and ID adapters before enabling dependent endpoints. The data, verified offline experiments and standalone constraint pipeline are stable enough to use as development references. Keep benchmarking claims within the verified task and population. No fix or Phase 10 implementation was applied during this audit.
