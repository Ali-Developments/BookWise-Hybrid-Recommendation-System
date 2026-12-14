# Phase 07 matrix factorization

The phase adds two latent-factor models trained on matched interaction history alone, with no catalog metadata involved, and never on a shared signal: an explicit model that predicts ratings from biased matrix factorization trained with minibatch SGD, and an implicit model that estimates preference from confidence-weighted alternating least squares in the Hu-Koren-Volinsky (HKV) formulation. A stored zero still means one touch and is never read as a dislike, explicit and implicit rows never merge, and both models expose the project's recommendation contract unchanged. The Phase 03-06 modules are untouched, and the implementation is pure NumPy - no scikit-learn or scipy.

## Algorithm and design choices

| Choice | Detail |
| --- | --- |
| Explicit model | `r_hat(u, i) = mu + b_u + b_i + p_u^T q_i` with `L = sum (r_ui - r_hat)^2 + lambda (||p||^2 + ||q||^2 + b_u^2 + b_i^2)` over explicit rows only. The global mean `mu` is fixed at the training mean; biases start at zero; factors start from a fixed-seed Gaussian. Each epoch shuffles rows with the fit seed, walks minibatches of 8,192, computes every gradient from the parameters current at the start of the batch, and applies updates through a sort-reduce scatter so repeated identifiers accumulate exactly (the duplicate-index path of `np.add.at` is deliberately avoided). Predictions are clipped to [1, 10]. |
| Implicit model | HKV with `p_ui = 1` observed, `c_ui = 1 + alpha * r_ui`, `r_ui = 1` per recorded touch: `x_u = (Y^T Y + alpha * sum_Omega r y y^T + lambda I)^-1 * sum_Omega (1 + alpha * r) y`, and symmetrically for `y_i`. Missing pairs keep confidence 1 and preference 0 - they are never treated as confirmed negatives. This is exactly Spark's implicit ALS update (`ls.merge(YtY)` over all factors plus `ls.add(y, 1 + alpha*r, alpha*r)` per observed pair), verified against the Spark source; the global terms are formed once per iteration and per-reader/per-book sums come from a chunked outer-product segment reduction, so no dense user-item matrix ever exists. |
| Signal separation | `ExplicitMatrixFactorization` rejects a frame without explicit rows ("No explicit ratings present in the supplied interactions"), `ImplicitMatrixFactorization` rejects a frame without zero-valued rows; asserted in both directions in the notebook. |
| Selection protocol | The seed-42 split first carves the final test holdout (20 percent, never touched during selection), then a seed-43 validation carve from the remaining pool trains hyperparameters and drives early stopping only: explicit pool 316,365 = fit 265,065 + validation 51,300, test 67,477; implicit pool 524,782 = fit 428,752 + validation 96,030, test 122,512. After selection, the chosen configuration is refit on the full pool with the selected budget and the test set is evaluated once. |
| Explicit search space | Four configurations spanning `factors in {8, 16, 32}`, `lr in {0.005, 0.01}`, `reg in {0.05, 0.1}` (the exact grid is printed in the notebook), at most 30 epochs, patience 4, best epoch's parameters restored. |
| Implicit search space | `alpha in {20, 80}`, factors fixed at 16, `reg = 0.1`, at most 12 iterations, patience 4, validation NDCG@10 on a fixed seed-42 sample of 300 validation readers, best iteration's factors restored. |
| Divergence guard | A minibatch update that accumulates `n` rows of one reader or book stays stable only while `lr * n * (1 + reg) < 2`; `fit` raises a loud `RuntimeError` on a non-finite loss instead of returning silent NaN. On the full explicit pool the densest reader contributes about 142 rows per batch, giving `lr * n * (1 + reg) = 0.78` against the limit of 2 (recurrence multiplier 0.217), and the densest book about 16 rows (0.09) - comfortably inside. |
| Ranking and fallback | Ranking reuses the Phase 06 protocol verbatim (eligibility at 5 or more interactions, seed-42 sample of 5,000 eligible readers, relevance = held-out rating at least 7 explicit / any held-out touch implicit, candidates = indexed training items minus the reader's training history, training-only popularity baseline over the same universe). Readers without model signal receive the flagged popularity fallback; explicit tie-breaks are ascending ISBN. |

Observed on the full matched data: the explicit index holds 68,091 readers and 131,070 items over 316,365 rows in 5.6 MB, built in 0.4 s; the refit explicit model (30 epochs) trains in 24.1 s to train RMSE 1.3728 and occupies 41.3 MB; the refit implicit model (8 iterations) trains in 57.6 s and occupies 52.4 MB (52,451 readers, 178,533 items).

## Functionality and correctness checks

* Signal separation asserted: each model rejects the other signal's frame by construction; reader 8's 6 training rows index correctly, and identifier probes confirm held-out pairs are invisible while training pairs are visible.
* Determinism: two fits with identical seed and data produce bit-identical `P`, `Q`, and `b_u` (asserted with `np.array_equal`), and the same seed reproduces identical selections.
* Contract: every known history entry is excluded from results regardless of its value; factorized results carry `fallback_level=None`; an unknown reader falls back to flagged popularity; an impossible pair (`ZZZZZZZZZZ` or an unknown reader) returns `None` instead of an invented rating; `predict_rating` on the implicit model does not exist at all, and calling it on the explicit model with an invalid user raises rather than substituting popularity.
* Implicit preference contract: over 2,000 sampled pairs (seed 42) the median estimated preference of observed touches is 1.896e-01 while the median untouched pair scores 2.407e-06 - five orders of magnitude apart - on an arbitrary latent scale that is never clipped to 1-10 and never reported as a rating. (Single pairs are not decisive - an unobserved pair can individually outscore a weak touch - so the contract is asserted on sampled medians.)
* Save/load round trips restore predictions and recommendations exactly for both models.
* Tests: 24 new unit tests in `tests/test_matrix_factorization.py` cover signal rejection, splitting determinism, SGD convergence and guard, contract behaviour, save/load, HKV solve correctness, validation restore, and preference semantics; the full suite runs 80 tests green.

## Leakage-free holdout evaluation

The split protocol is fixed a priori (seed 42, 20 percent holdout, at least 2 rows kept in training, validation carved with seed 43 from the pool only). Leakage checks pass directly against the fitted models: all 67,477 held-out explicit pairs are invisible, 18,766 items whose every explicit interaction was held out are absent from the model and its popularity baseline, and all 122,512 held-out implicit touches are invisible.

### Hyperparameter selection (validation only)

| factors | lr | reg | epochs run | best epoch | val RMSE | train RMSE |
| --- | --- | --- | --- | --- | --- | --- |
| 8 | 0.010 | 0.05 | 18 | 14 | 1.5815 | 1.3064 |
| 16 | 0.010 | 0.05 | 18 | 14 | 1.5814 | 1.2990 |
| 32 | 0.010 | 0.10 | 18 | 14 | 1.5812 | 1.3262 |
| 16 | 0.005 | 0.10 | 30 | 30 | 1.5811 | 1.3702 |

Selected `{factors: 16, lr: 0.005, reg: 0.1}` at epoch 30 with validation RMSE 1.5811 (64.1 s total in the notebook run, validation only, test untouched). The full per-epoch validation curves are printed in the notebook; note that the three faster-learning configurations all stop by early stopping around epoch 14-18 with nearly identical validation RMSE (1.5812-1.5815), so the grid's winner is decided by a margin of 0.0004 - the honest reading is that the configurations are statistically indistinguishable on this validation carve and the chosen one is simply the best measured.

The chosen configuration is then refit on the full seed-42 pool for exactly 30 epochs (train RMSE 1.3728, 22.6 s), and only afterwards is the test holdout scored once.

### Rating prediction on the test holdout

| Method | Coverage | RMSE | MAE |
| --- | --- | --- | --- |
| Explicit MF (this phase) | 0.710 | **1.5798** | 1.2214 |
| Item-based CF (Phase 06) | 0.171 | 1.7883 | 1.2594 |
| Global-mean baseline | 1.000 | 1.8425 | 1.5016 |
| User-mean baseline | 1.000 | 1.6382 | 1.2435 |
| Item-mean baseline | 1.000 | 1.9464 | 1.5398 |

Matrix factorization answers 71 percent of the holdout - over four times the collaborative coverage - with the lowest RMSE of any method evaluated (1.5798, beating the user-mean baseline's 1.6382 as well as item CF's 1.7883) and the lowest MAE of any method (1.2214, ahead of the user-mean baseline's 1.2435 and item CF's 1.2594). Coverage is reported beside accuracy so the two cannot be read apart: the 29 percent the model cannot answer are pairs whose reader or book never appears in training.

### Explicit ranking - an honest loss

| Method | P@10 | R@10 | NDCG@10 | Catalog coverage | Distinct-author ratio | Latency |
| --- | --- | --- | --- | --- | --- | --- |
| Explicit MF | 0.000279 | 0.000814 | 0.000543 | 0.000328 | 0.897509 | 19.2 ms |
| Popularity baseline (train) | 0.003306 | 0.012614 | 0.008431 | 0.000063 | 0.997928 | n/a |

4,295 readers evaluated (705 skipped without a relevant holdout), zero fallbacks, identical protocol to Phase 06. **Honest finding: the explicit factorized ranker loses to popularity on all three relevance metrics** (0.08x P@10, 0.06x R@10, 0.06x NDCG@10) and also trails the Phase 06 item-based CF result (P@10 0.001956) on the same protocol. No parameter was tuned against this result; it is reported as measured.

Root-cause probes were run to explain the loss rather than to retune:

* **Rating-scale saturation is not the cause.** Only 33,736 of 131,070,000 probed candidate scores (0.026 percent) sit at the 10.0 clip, only 120 of 1,000 probed readers have any clipped candidate, and 834 of 10,000 top-10 slots (8.3 percent) are clipped, with a mean of 9.29 distinct values per top-10 list - the lists are not collapsed onto a single ceiling value.
* **The ranking is dominated by the item bias, not by factors.** The standard deviation of the user-factor contribution to scores is 0.000756 while the item-bias standard deviation is 0.285646 - the bias is about 378x larger. Re-scoring the same readers with user factors removed changes the top-100 set by only 0.1 percent (mean overlap 0.999167).
* **The bias ordering is the wrong ordering for relevance.** The model's top-100 items overlap the frequency top-100 in only 3 of 100 slots (top-10: 0 of 10), yet among held-out readers with at least 7 explicit rows, the frequency top-100 covers 2,433 of 50,996 relevant rows (4.771 percent) while the bias top-100 covers 319 (0.626 percent) - 7.6x less. The learned bias encodes average rating (a "best-reviewed" ordering), while this holdout's relevance definition is "rated at least 7", which on Book-Crossing is effectively a popularity-flavoured signal the bias does not capture.
* **Lists are nearly reader-independent.** Among 300 probed readers the model produces only 25 distinct top-10 lists (popularity produces 22), and a sample list is a smooth bias-ordered sequence (9.175, 9.168, 9.109, ...). With factor contributions at 0.0008 standard deviation, personalization is numerically present but practically invisible at rank 10.

In short: on this data the explicit factorization reproduces the global structure (hence the strong RMSE) but its within-list ordering reduces to an item-bias ranking that is anti-correlated with the holdout's relevance definition. The result is honest, the root cause is measured, and fixing it would require either a different relevance notion or features this dataset does not contain - not parameter tuning on the test set.

### Implicit ranking - a win

Selection on validation NDCG@10 chose `alpha = 20.0` (best iteration 8, val NDCG 0.0137) over `alpha = 80.0` (best iteration 4, val NDCG 0.0132). The full pool refit runs 8 iterations in 57.6 s.

| Method | P@10 | R@10 | NDCG@10 | Catalog coverage | Reachable coverage | Distinct-author ratio | Latency |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Implicit MF (HKV-ALS) | 0.009800 | 0.015516 | 0.016983 | 0.006788 | 0.010317 | 0.838940 | 21.4 ms |
| Popularity baseline (train) | 0.008160 | 0.013436 | 0.015598 | 0.000099 | n/a | 0.882340 | n/a |

5,000 readers evaluated (none skipped), zero fallbacks. **The implicit factorizer beats the popularity floor on every relevance metric** (1.20x P@10, 1.16x R@10, 1.09x NDCG@10) while recommending 0.68 percent of the catalog instead of roughly ten blockbusters. Against Phase 06 on the identical protocol, item-based implicit CF still ranks higher (P@10 0.015780), so the honest cross-phase reading is: factorization wins on rating prediction and beats the popularity floor on implicit ranking, but item CF remains the strongest implicit ranker in the project so far - the hybrid phase will re-measure all methods on one shared protocol before any comparison is drawn.

## Limitations

Matrix factorization can only recombine what training interactions imply: readers and items without training rows are unreachable (the 0.710 explicit prediction coverage and the flagged popularity fallback state exactly where the boundary lies), and cold-start share is zero by construction. The explicit ranker's loss to popularity is a property of this data and protocol, measured and explained rather than tuned away. The implicit model's preference scale is arbitrary and shrunk: because the HKV objective gives every unobserved pair confidence 1, factor vectors of very sparse readers are strongly regularized toward zero - a minority of one-touch readers receive near-zero preference magnitudes (an honest consequence of the formulation, shared with Spark's implementation), so their scores are well-defined in order but tiny in magnitude. Both models inherit the dataset's core limits: no timestamps, so no popularity drift or temporal validation; an untimestamped 1-10 scale with heavy 0-encoding; and structural sparsity (mean 5.6 explicit ratings per reader) that caps how much latent structure 16 factors can recover. SGD and ALS results are seed-dependent to the usual degree; all reported numbers use seed 42.

## Handover findings

Commit `254f9a7` already contains the explicit SGD and implicit ALS implementations, the notebook, and the tests. The current explicit fit uses a fixed seed for factor initialization and row shuffling and a stable sort plus segment reduction for duplicate-index batch updates. The full-data twin-fit cell passed with exact factor and user-bias equality, without changing its assertions. The prior failing implementation and notebook generator are absent from the repository, so the historical failure's precise trigger and the generator text edits cannot be independently attributed. The committed notebook itself executed the twin-fit and saturation cells.

The rerun reproduced explicit RMSE 1.5798 and MAE 1.2214 at 71.04% prediction coverage. The saturation probe reproduced the 120 readers with a clipped candidate, 9.286 mean distinct top-ten scores, a 0.000756 factor contribution standard deviation compared with 0.285646 item-bias standard deviation, and 0.999167 mean top-100 overlap after removing user factors. Clipping can affect individual ties. The measured item-bias dominance and poor overlap with relevant held-out books explain the broader ranking deficit. The handover therefore preserves the scoring contract and reports the ranking loss.

## Execution commands

```powershell
.venv/Scripts/python.exe -B -m unittest tests.test_matrix_factorization -v
$env:PYTHONIOENCODING = 'utf-8'
.venv/Scripts/python.exe -B tests/run_data_audit.py --phase 7
```

The Phase 07 notebook executes in a fresh project kernel through the same runner as the data audit. [Phase 07 notebook](../notebooks/07_matrix_factorization.ipynb)
