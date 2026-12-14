# Phase 09 comparative evaluation

## Protocol

Warm explicit and implicit tracks reuse the matching seed-42 Phase 06/07 per-reader split, with a 20% holdout and at least two training interactions. The explicit split has 316,365 training and 67,477 test ratings. The implicit split has 524,782 training and 122,512 test touches. Eligible readers have at least five interactions in their track's signal and a nonempty relevant holdout. A fixed seed samples 240 from each shared eligible pool. Explicit relevance is a held-out rating of at least 7. Implicit relevance is a held-out touch. Learned popularity, CF and factorization statistics only use the respective training rows. The content index uses query-time catalog metadata, which is available for all catalog books and includes no rating information. Ratings-only ISBNs are outside the catalog.

The candidate universe is the exact catalog minus the training history. Each ranker may reach a smaller subset. Warm CF and MF are scored without fallback. The hybrid uses the fixed default RRF configuration, including its flagged popularity fill. Matrix factorization options were selected using the earlier Phase 07 validation carve. No settings were chosen on these benchmark outcomes.

Metrics are macro averages over all 240 sampled readers, including empty result lists as zero. Precision divides by 10, recall by the number of relevant held-out ISBNs, NDCG by the ideal binary DCG for up to ten items, and AP by the smaller of 10 and the relevant count. Catalog coverage is distinct returned ISBNs divided by 271,360. Request coverage is the proportion with at least one result. Unjudged items receive no relevance credit.

## Warm ranking

| Signal | Method | Precision@10 | Recall@10 | NDCG@10 | MAP@10 | Catalog coverage | Request coverage | Mean list |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| explicit | Popularity | 0.002917 | 0.008036 | 0.004606 | 0.001657 | 0.0052% | 100.00% | 10.00 |
| explicit | Content | 0.009167 | 0.036448 | 0.023126 | 0.012497 | 0.7923% | 100.00% | 10.00 |
| explicit | Item CF | 0.001250 | 0.003504 | 0.003565 | 0.002153 | 0.3858% | 92.92% | 8.73 |
| explicit | Matrix factorization | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.0144% | 100.00% | 10.00 |
| explicit | Hybrid RRF | 0.006250 | 0.024423 | 0.013334 | 0.006119 | 0.4536% | 100.00% | 10.00 |
| implicit | Popularity | 0.008750 | 0.013999 | 0.013690 | 0.005735 | 0.0055% | 100.00% | 10.00 |
| implicit | Content | 0.011250 | 0.033257 | 0.025266 | 0.014933 | 0.7894% | 100.00% | 10.00 |
| implicit | Item CF | 0.017917 | 0.026934 | 0.029038 | 0.014287 | 0.6173% | 95.42% | 9.35 |
| implicit | Matrix factorization | 0.008333 | 0.012651 | 0.012471 | 0.005285 | 0.1784% | 100.00% | 10.00 |
| implicit | Hybrid RRF | 0.017500 | 0.037205 | 0.034451 | 0.018947 | 0.4197% | 100.00% | 10.00 |

Content led the explicit track. The explicit factorizer did not retrieve a relevant top-10 book on this smaller paired sample, though it produced predictions and lists. The larger Phase 07 evaluation measured a small nonzero precision and the same ranking deficit against popularity. In the implicit track, item CF had the highest precision and hybrid had the highest recall, NDCG, and MAP. Hybrid improvements were task-dependent.

## Rating prediction

The explicit track used a seed-42 sample of 5,000 held-out ratings. Available-pair scores describe each method's own prediction coverage. The shared columns use the same 900 pairs covered by all methods.

| Method | Available coverage | Available RMSE | Available MAE | Shared RMSE | Shared MAE |
| --- | ---: | ---: | ---: | ---: | ---: |
| Training mean | 100.0% | 1.83655 | 1.50024 | 1.76578 | 1.45827 |
| Item CF | 18.0% | 1.69982 | 1.21164 | 1.69982 | 1.21164 |
| Explicit MF | 71.7% | 1.57468 | 1.22503 | 1.47114 | 1.14663 |

Explicit MF had the best errors on the common pairs. Its available-pair MAE is slightly higher than item CF's available-pair MAE, which was measured on a narrower set.

## Cold-reader ranking

The separate seed-42 user-disjoint split trains on 297,590 catalog-matched explicit ratings and samples 240 readers from the 11,507 held-out users with at least one relevant book. Each ranker sees the same profiles and has no reader interaction history. All three methods recommended at least one item to every sampled reader.

| Method | Precision@10 | Recall@10 | NDCG@10 | MAP@10 | Catalog coverage | Mean list |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Popularity | 0.003333 | 0.011852 | 0.009227 | 0.005975 | 0.0037% | 10.00 |
| Demographic | 0.002500 | 0.003535 | 0.002731 | 0.000902 | 0.1036% | 9.41 |
| Hybrid RRF | 0.002083 | 0.005332 | 0.003738 | 0.001588 | 0.0479% | 10.00 |

Popularity led on observed relevance, while demographic and hybrid returned a wider set of catalog titles. On the first combined execution, the cold track exposed a join defect in the evaluation adapter. The warm path had converted interaction user IDs to integers before passing the shared frame to the cold path, which joins against strings. The fix confines integer conversion to the warm models and keeps the cold reader keys consistent with the exported schema.

## Cold items and knowledge requirements

The Phase 05 rerun and Phase 08 examples cover catalog books without observed interactions. The Phase 08 seed `044990671X` returned metadata-based matches without a trained interaction row. This establishes retrieval capability for an unrated catalog book, separate from a cold-item relevance benchmark. Knowledge-based requests are evaluated for constraint satisfaction in the Phase 04 and 08 notebooks. Book-Crossing has no recorded author, publisher, or year requirements per reader, so the ranking table does not substitute manufactured preferences for that task. [Phase 04 checks](04_knowledge_based_recommendation.md) · [Phase 05 cold-item checks](05_content_based_recommendation.md) · [Hybrid architecture](08_hybrid_recommendation.md)

## Limits and reproduction

| Track | CF preparation | MF fit | CF index | MF index | Mean hybrid latency |
| --- | ---: | ---: | ---: | ---: | ---: |
| Warm explicit | 3.13 s | 26.61 s | 18.07 MiB | 39.42 MiB | 49.24 ms |
| Warm implicit | 3.81 s | 59.00 s | 32.08 MiB | 49.98 MiB | 52.18 ms |
| Cold readers | — | — | — | — | 25.56 ms |

The final warm runs took 238.23 s in total. Cold demographic preparation took 3.93 s. Factorization fit times exclude sparse-index construction. The Phase 09 notebook passed both code cells in a fresh project kernel.

The warm and cold populations have distinct eligibility rules. Compare rankers within a track. Small sampled hit counts, single-seed data, partial judgments, no timestamps, and ISBN-level edition duplication limit generalization. Full-catalog static metadata availability is an assumption of this evaluation. Timing measures this execution environment and index memory omits temporary arrays and Python object overhead.

```powershell
$env:PYTHONIOENCODING = 'utf-8'
$env:OPENBLAS_NUM_THREADS = '1'
.venv/Scripts/python.exe -B tests/run_data_audit.py --phase 8 --phase 9
.venv/Scripts/python.exe -B -m unittest discover -s tests -v
```
