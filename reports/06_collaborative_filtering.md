# Phase 06 collaborative filtering

The recommender learns item-to-item similarity from matched interaction history alone, with no catalog metadata involved. Two signals run side by side and never merge: explicit rows are ratings from 1 to 10, scored with item-mean-centred adjusted cosine and usable for rating prediction; implicit rows are the dataset's zero-valued entries, meaning a reader touched a book, modelled with plain binary cosine. A zero is never read as a dislike. The Phase 03-05 modules are unchanged.

## Algorithm and design choices

| Choice | Detail |
| --- | --- |
| Item-based over user-based | Reader histories are extremely sparse (68,091 explicit readers over 383,842 ratings, mean 5.6), so user neighbourhoods would be tiny and unstable. Item co-occurrence is computed once offline and explains naturally as "readers who touched X also touched Y". |
| Explicit similarity | Adjusted cosine `sum((r_ui - m_i)(r_uj - m_j)) / sqrt(sum((r_ui - m_i)^2) * sum((r_uj - m_j)^2))` over shared readers, centred by each reader's own training mean to remove rating-scale bias. Zero denominators map to 0; zero-similarity pairs are dropped; negative similarities are kept as meaningful anti-correlation. |
| Implicit similarity | Binary cosine `count(i, j) / sqrt(support(i) * support(j))`, bounded to [0, 1]. |
| Support thresholds | `min_item_support=5` interactions per item and `min_pair_count=2` shared reader histories, both counted on training rows only. |
| Power-reader cap | Each reader contributes pairs from at most `max_history=100` supported items, sampled with a fixed per-user seed (`default_rng((seed, user))`), which bounds pair-building memory without making output seed-order dependent. |
| Scoring | Explicit: `mean_u + sum(sim * (r_uj - mean_u)) / sum(|sim|)` over the reader's supported training history, clamped to [1, 10]; the reader mean covers the full history. Implicit: weighted sum of similarities, one unit per touch. |
| Tie-breaking | Ascending ISBN everywhere, because items are indexed in ascending ISBN order. |
| Fallback | Readers without collaborative signal receive popularity counted on training interactions only, flagged `fallback_level="popularity"` so it can never be mistaken for a model score. |

Observed on the full matched data: the explicit model fits in 3.3 s (68,091 readers, 149,836 items, 383,842 ratings, 13,787 indexed items, 159,249 pairs, 24.4 MB); the implicit model in 4.5 s (52,451 readers, 201,623 items, 647,294 touches, 26,453 indexed items, 346,516 pairs, 41.5 MB). Pair statistics: explicit mean similarity 0.278719 with 32.60 percent negative pairs; implicit mean 0.057304 with no negative pairs, as required by binary cosine. Mean shared readers per pair: 2.46 explicit, 2.44 implicit.

## Functionality and correctness checks

* `similar_items` returns signed similarity with an explanation naming the formula and shared-reader count; unknown ISBNs raise `ValueError`, items without qualifying pairs return an empty list. Verified symmetric on 500 mutual neighbour pairs of `0316666343` (maximum difference below 1e-6), scores sorted descending and bounded to [-1, 1] explicit and [0, 1] implicit.
* `recommend` accepts exactly one of `user_id` or `history`, excludes every known history entry from the results, and is deterministic across repeated calls. An unknown reader receives the flagged popularity fallback; `fallback=False` returns an empty list instead. Explicit histories must map ISBN to a rating in [1, 10]; implicit histories reject negative weights; a weight of zero keeps the exclusion but contributes nothing to the score.
* `predict_rating` returns a value in [1, 10] when evidence exists and `None` for unknown readers, unknown or unsupported items, and pairs with no collaborative evidence. It never substitutes popularity for a missing prediction. The implicit model rejects rating prediction outright.
* `similar_users` is an on-demand reader-to-reader scan over full supported item sets (the `max_history` cap bounds pair building only), returning binary-cosine similarity with shared-item counts; it is not used in the ranking path.
* Signal separation asserted: the two models index different item sets, each rejects the other's rows by construction, and reader 11676's 4,201 stored zeros produce 10 collaborative recommendations rather than a fallback.

## Leakage-free holdout evaluation

Split protocol fixed a priori: seed 42, 20 percent of every reader's matched rows held out, at least 2 rows kept in training, readers with too few rows entirely in training. The split helper sorts rows into ascending (User-ID, ISBN) order before drawing, so the same input and seed always reproduce identical frames. Training and holdout are asserted disjoint at the pair level, and the fitted model is queried directly on a systematic sample: all 67,477 held-out explicit pairs are invisible to it, while training pairs remain visible. 18,766 items whose every explicit interaction was held out are absent from the model's item list and from its popularity baseline. The implicit split repeats every check: 122,512 held-out touches invisible.

Explicit ranking uses eligibility fixed at 5 or more matched explicit interactions (the Phase 05 rule), a seed-42 sample of 5,000 of 12,787 eligible readers, the reader's complete training history as profile (adjusted cosine uses all ratings, not only liked ones), relevance = held-out rating of at least 7, candidates = indexed training items minus the full training history, and a training-only popularity baseline over the same candidate universe. After skipping 705 readers without a relevant holdout, 4,295 readers were evaluated in 17.1 s (4.0 ms per reader; mean list length 9.5; 344 readers, 8.01 percent, received the fallback).

| Method | P@10 | R@10 | NDCG@10 | Catalog coverage | Reachable coverage | Distinct-author ratio | Cold-start share |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Item-based CF (explicit) | 0.001956 | 0.008267 | 0.005063 | 0.017298 | 0.035813 | 0.894518 | 0.000000 |
| Popularity baseline (train) | 0.003306 | 0.012614 | 0.008431 | 0.000063 | n/a | 0.997928 | n/a |

**Honest finding: on this protocol the explicit collaborative ranker loses to the popularity baseline on all three relevance metrics** (0.59x P@10, 0.66x R@10, 0.60x NDCG@10). Two observed causes: the candidate universe is only the 11,108 indexed training items (3.58 percent reachable coverage), and adjusted-cosine predictions on this sparse data saturate - spot checks show predictions clipped at exactly 10.0 for heavy readers - so within-list ranking carries little signal above the popularity ordering. The result is reported as measured; no parameter was tuned on it.

Rating prediction was scored on every held-out explicit row: 11,529 of 67,477 rows answered (coverage 0.171), RMSE 1.7883, MAE 1.2594, 3,706 rows per second. The remaining 82.9 percent return `None` rather than an invented number; coverage is reported alongside accuracy precisely so the two cannot be read apart.

Implicit ranking repeats the identical protocol (seed 42, holdout 0.2, min_train 2, eligibility at 5 or more implicit interactions, 5,000 of 11,380 eligible readers, relevance = any held-out touch, training-only popularity baseline). 5,000 readers evaluated in 18.0 s (3.6 ms per reader; 272 readers, 5.44 percent, received the fallback), with no reader skipped.

| Method | P@10 | R@10 | NDCG@10 | Catalog coverage | Reachable coverage | Distinct-author ratio |
| --- | --- | --- | --- | --- | --- | --- |
| Item-based CF (implicit) | 0.015780 | 0.020848 | 0.025285 | 0.040006 | 0.060807 | 0.895780 |
| Popularity baseline (train) | 0.008160 | 0.013436 | 0.015598 | 0.000099 | n/a | 0.882340 |

The implicit collaborative ranker beats the popularity floor on every relevance metric (1.93x P@10, 1.55x R@10, 1.62x NDCG@10) while recommending 4.0 percent of the catalog instead of roughly ten blockbusters, and it is more author-diverse than the explicit lists. Against Phase 05, the content-based P@10 of 0.013422 on its own split sits between the two collaborative results; the splits and candidate universes differ by protocol, so the hybrid phase will re-measure all methods on one shared protocol before drawing comparisons.

## Limitations

Collaborative filtering can only describe what training interactions already imply. Items below the support threshold and readers without collaborative evidence are unreachable by ranking, so catalog coverage is structurally capped at the indexed item list and cold-start share is zero by construction - the honest counterweight to Phase 05, whose content vectors reach books with no interactions at all. Rating prediction answers only rows whose items and neighbours exist; the 0.171 coverage states exactly how much of the holdout that is. Adjusted cosine over a sparse, untimestamped dataset cannot separate popularity drift from genuine preference change, negative similarities are noisy at low co-occurrence, and the reader-to-reader scan is an on-demand extra rather than part of the ranking path.

## Reproduce

```powershell
.venv/Scripts/python.exe -B -m unittest tests.test_collaborative -v
$env:PYTHONIOENCODING = 'utf-8'
.venv/Scripts/python.exe -B tests/run_data_audit.py
```

The Phase 06 notebook executes in a fresh project kernel through the same runner as the data audit. [Phase 06 notebook](../notebooks/06_collaborative_filtering.ipynb)
