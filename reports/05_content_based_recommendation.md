# Phase 05 content-based recommendation

The recommender builds one TF-IDF vector per catalog record from verified metadata only: title, author, publisher, and publication decade. Book-Crossing has no genre, category, or description columns, so none are invented, and the image URL columns are never used as semantic content. Cosine similarity ranks books against a selected ISBN or against an aggregated profile of previously liked books. The Phase 03 and Phase 04 modules are unchanged.

## Feature engineering

| Choice | Detail |
| --- | --- |
| Field namespaces | Terms are prefixed `t:` (title), `a:` (author), `p:` (publisher), `d:` (decade), so fields can never collide. |
| Title preprocessing | Case-folded, alphanumeric tokens, small English stopword list removed; a title made only of stopwords keeps its raw tokens. |
| Year handling | One decade token such as `d:1990s` from the cleaned publication year; missing years omit the token. |
| Term weighting | Sublinear term frequency `1 + log(tf)` and smoothed inverse document frequency `log((1 + N) / (1 + df)) + 1`. |
| Normalization | Each row is L2-normalized, so cosine similarity is a dot product in `[0, 1]`. |
| Vocabulary control | `min_df=2` by default: a term in a single document cannot link two documents and only inflates that document's norm. |
| Storage | float32 CSR document rows plus a contiguous inverted index; ties break by ascending ISBN. |

Observed on the processed catalog: 271,360 records, 271,357 indexed (the 3 metadata-alignment-suspect records are never indexed), 72,432 retained terms, 49.0 MB of index arrays, fit in 12.4 s. Missing metadata is rare: 1 author, 2 publishers, 4,634 publication years. All 1,209 catalog books without any recorded interaction carry usable content features and are reachable through the cold-start list.

## Functionality and correctness checks

* `similar_books` returns ISBN, title, author, publisher, year, similarity, and an explanation naming the shared fields and strongest terms. Unknown or invalid ISBNs raise `ValueError`; records without usable content features return an empty list.
* `recommend_for_history` aggregates liked books into an L2-normalized weighted profile, which is mathematically equivalent to ranking by mean cosine similarity to those books. Every history entry is excluded from the results; weights are honored (scaling all weights by a power of two leaves the ranking bit-identical); a weight of zero removes only profile and explanation contributions.
* `cold_start` returns unrated books with title and author present, ranked by metadata distinctiveness, with similarity reported as 0.0 because no query exists.
* Verified in the notebook: unit row norms (sum of squared weights = 1.000000), symmetric similarity on 3 mutual neighbor pairs (max difference 0.00e+00), a known same-author and same-title pair ranking first with decreasing scores, deterministic repeated calls, and a metadata-alignment-suspect record returning an empty list.

## Leakage-free holdout evaluation

Book-Crossing has no timestamps, so evaluation uses a fixed-seed interaction split: seed 42, hold out 20 percent of each user's matched explicit interactions while keeping at least 2 in training, users eligible at 5 or more explicit interactions. Training and holdout are asserted disjoint. Features come only from metadata, which contains no rating information, so no interaction signal can enter the vectors. The profile uses training ratings of at least 7, weighted by the rating; relevance is a held-out rating of at least 7; all training interactions are excluded from candidates. The baseline ranks popularity counted on training interactions only. No parameter was tuned on these results.

Split observed: 12,787 eligible users, 5,000 sampled for evaluation, 242,148 training and 60,070 holdout explicit interactions, disjoint. After skipping 85 readers without a liked training book and 631 without a relevant holdout, **4,284 readers** were evaluated in 61.5 s (14.4 ms per reader; mean recommendation latency 12.8 ms).

| Method | P@10 | R@10 | NDCG@10 | Catalog coverage | Mean distinct-author ratio | Cold-start share |
| --- | --- | --- | --- | --- | --- | --- |
| Content-based TF-IDF | 0.013422 | 0.048408 | 0.032527 | 0.083715 | 0.390710 | 0.002638 |
| Popularity baseline (train) | 0.003525 | 0.012249 | 0.009251 | 0.000037 | 0.901831 | 0.000000 |

Content-based ranking beats the popularity floor on every relevance metric (3.8x P@10, 3.9x R@10, 3.5x NDCG@10) while recommending 8.4 percent of the catalog instead of ten blockbusters, and it is the only method that can reach books with no recorded interaction. Its lists are less author-diverse than the popularity top ten, because shared metadata clusters same-author books together.

## Limitations

Content-based filtering reasons only about metadata wording. Two books with similar titles are not automatically enjoyed by the same reader, coverage is bounded by the retained vocabulary, and a cosine near 1.0 is not evidence of relevance, which is why relevance is measured on the holdout instead. The hybrid engine of a later phase will combine this signal with demographic and collaborative evidence.

## Reproduce

```powershell
.venv/Scripts/python.exe -B -m unittest tests.test_content_based -v
$env:PYTHONIOENCODING = 'utf-8'
.venv/Scripts/python.exe -B tests/run_data_audit.py
```

The Phase 05 notebook executes in a fresh project kernel through the same runner as the data audit. [Phase 05 notebook](../notebooks/05_content_based_recommendation.ipynb)
