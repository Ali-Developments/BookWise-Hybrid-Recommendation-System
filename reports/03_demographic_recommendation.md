# Phase 03 demographic recommendation

The model reads the three verified Phase 02 CSVs using the manifest schema. It works with existing readers and with new readers who supply an age, a location, both, or neither. It only ranks books with exact catalog ISBNs and uses explicit 1–10 ratings to estimate preferences. Zero-valued implicit interactions remain available for excluding already seen books for existing users.

## Grouping and score

Age bands are configurable, contiguous whole-year ranges covering 5–100. The default is 5–17, 18–24, 25–34, 35–44, 45–54, 55–64, and 65–100. The bands provide useful adult subdivisions with broader ranges at the extremes. The location key accepts three non-placeholder components and trims and case-folds each component. It never fills in a missing locality or country. The processed source text remains unchanged.

The default minimums are 20 distinct contributing users and 30 explicit catalog ratings per demographic cohort, and 2 explicit ratings per book within its selected ranking. The algorithm tries age plus location, then age, then location, then global. If the first supported cohort has no eligible unseen books, it tries the next level. A result may contain fewer than the requested number of books.

The ranking score is `(n × group_mean + m × global_mean) / (n + m)`. Here `n` is the book's explicit rating count in the group, and `m` is 10 by default. The global prior is the mean of explicit catalog ratings from training users only. The model sorts by descending score, descending support, and ascending ISBN. Scores near the global prior can reflect few ratings. Check support before interpreting small score differences.

| Age band | Registered users | Contributing users | Catalog-matched explicit ratings |
| --- | ---: | ---: | ---: |
| 5–17 | 11,428 | 2,529 | 9,522 |
| 18–24 | 32,004 | 6,308 | 30,869 |
| 25–34 | 50,767 | 12,116 | 92,379 |
| 35–44 | 32,690 | 8,649 | 65,873 |
| 45–54 | 23,152 | 5,946 | 47,457 |
| 55–64 | 12,493 | 3,394 | 16,655 |
| 65–100 | 4,314 | 1,320 | 5,263 |
| Unknown | 112,010 | 27,829 | 115,824 |

All seven age bands had rankable books. Of 19,762 observed age-and-location pairs with catalog-matched explicit ratings, 159 met both cohort thresholds and 128 also had a book meeting the item threshold. The full-data model had 411 usable location-only cohorts and a prior of 7.626701 from 383,842 explicit catalog ratings.

## Actual recommendation and fallback checks

The full-data notebook requested the top three results for each scenario. All eight returned catalog ISBNs, with no duplicates or history matches when exclusion applied.

| Request | Level used | First recommendation | ISBN | Score | Ratings |
| --- | --- | --- | --- | ---: | ---: |
| Age 25 and Chicago | Age and location | The Namesake | `0395927218` | 8.0223 | 2 |
| Age 25 only | Age | The Return of the King | `0345339738` | 9.1964 | 27 |
| Chicago only | Location | Harry Potter and the Sorcerer's Stone | `059035342X` | 8.4542 | 6 |
| Neither attribute | Global | The Return of the King | `0345339738` | 9.1985 | 77 |
| Existing reader 276725 with history exclusion | Global | The Return of the King | `0345339738` | 9.1985 | 77 |
| Small observed combined cohort | Age | Harry Potter and the Order of the Phoenix | `043935806X` | 9.1197 | 34 |
| Invalid age and Chicago | Location | Harry Potter and the Sorcerer's Stone | `059035342X` | 8.4542 | 6 |
| Age 25 and a placeholder location | Age | The Return of the King | `0345339738` | 9.1964 | 27 |

## Evaluation protocol

The fixed-seed user split is 80% training and 20% test, with seed 42. Each test user's entire interaction history is held out. Evaluate eligible users with at least one explicit catalog-matched held-out rating, and measure recommendation coverage and fallback distribution over that population. Precision@10, Recall@10, and binary NDCG@10 are macro averages over users with both a relevant held-out book and a nonempty ranking. Relevance starts at an explicit score of 7. Precision uses 10 as the denominator even when the list is shorter. Unjudged books receive no relevance credit. Use the stricter 40-user, 80-rating, 3-ratings-per-book setting only as a sensitivity check on the same split.

## Held-out results

The split contained 223,086 training users and 55,772 test users, with 908,798 and 240,982 interactions respectively. The training prior of 7.599177 used 297,590 catalog-matched explicit ratings. Test profiles had both attributes for 31,052 users, age only for 2,294, location only for 20,859, and neither for 1,567.

Both settings made recommendations for all **13,768 eligible test users**. Of those, **11,507** had a relevant held-out book and contributed to all three metrics.

| Settings | Precision@10 | Recall@10 | NDCG@10 | Catalog coverage | Average recommendations |
| --- | ---: | ---: | ---: | ---: | ---: |
| Default | 0.002850 | 0.006423 | 0.005037 | 0.4625% | 9.396 |
| Stricter | 0.002729 | 0.005995 | 0.004772 | 0.1024% | 9.479 |

| Settings | Age and location | Age | Location | Global |
| --- | ---: | ---: | ---: | ---: |
| Default | 796 | 7,403 | 2,083 | 3,486 |
| Stricter | 275 | 7,924 | 1,323 | 4,246 |

The stricter setting reduced combined-cohort coverage and catalog variety without improving the measured ranking metrics. The default evaluation repeated with identical results. Full eligibility coverage means every eligible test reader received at least one result. The low ranking scores and narrow catalog coverage show that few held-out relevant titles appeared in the top ten.

## Frozen comparison against global popularity

The baseline ranks ISBNs by the count of **all explicit training ratings**, with at least two per ISBN and ascending ISBN as the tie-breaker. The count does not depend on rating magnitude. It uses the same 271,360-book catalog, seed-42 user split, relevance threshold of 7, and K of 10 as the existing demographic run. The training source has 297,590 catalog-matched explicit ratings. Both rankings were fit from training users only. The benchmark verified disjoint interaction users, checked the demographic prior and training count, and reproduced the original demographic metrics. No settings were changed using the test outcomes.

Each segment uses the demographic model's actual fallback on each request. Popularity is evaluated on the same people in that segment. A user is eligible with at least one held-out explicit catalog rating. Both models returned recommendations for 100% of eligible users in every segment. Metrics average over the same paired users with at least one relevant held-out book and a nonempty list from both methods. Precision divides by 10, including for short lists. Recall divides by the user's distinct relevant held-out ISBNs. Binary NDCG discounts hits at rank r by 1/log2(r+1) and divides by the ideal discount sum for min(10, relevant ISBN count). Unjudged items contribute zero observed relevance. Average list length uses all eligible users in the row. Catalog coverage counts distinct recommended ISBNs across those users and divides by all 271,360 catalog ISBNs.

| Segment | Ranker | Eligible | Paired metric users | Precision@10 | Recall@10 | NDCG@10 | Catalog coverage | Mean list size |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| All eligible | Demographic | 13,768 | 11,507 | 0.002850 | 0.006423 | 0.005037 | 0.4625% | 9.396 |
| All eligible | Popularity | 13,768 | 11,507 | 0.005484 | 0.018552 | 0.013388 | 0.0037% | 10.000 |
| Age + location | Demographic | 796 | 678 | 0.004130 | 0.009060 | 0.008520 | 0.1282% | 5.667 |
| Age + location | Popularity | 796 | 678 | 0.007817 | 0.019909 | 0.018869 | 0.0037% | 10.000 |
| Age only | Demographic | 7,403 | 6,306 | 0.003774 | 0.006769 | 0.006137 | 0.0181% | 10.000 |
| Age only | Popularity | 7,403 | 6,306 | 0.006042 | 0.018975 | 0.013789 | 0.0037% | 10.000 |
| Location only | Demographic | 2,083 | 1,715 | 0.001924 | 0.010396 | 0.005357 | 0.3969% | 7.665 |
| Location only | Popularity | 2,083 | 1,715 | 0.004431 | 0.015884 | 0.011012 | 0.0037% | 10.000 |
| Global fallback | Demographic | 3,486 | 2,808 | 0.001033 | 0.002583 | 0.001528 | 0.0037% | 10.000 |
| Global fallback | Popularity | 3,486 | 2,808 | 0.004309 | 0.018904 | 0.012615 | 0.0037% | 10.000 |

Popularity led all three ranking metrics overall and within every segment. Demographics reached 1,255 distinct catalog ISBNs overall, while popularity returned the same ten. The demographic method also returned shorter lists in the combined and location-only segments. The age-only and global segments filled all ten slots yet still trailed popularity. The benchmark shows a trade-off between catalog breadth and observed held-out matches, and provides no evidence of a ranking gain from the current demographic scoring rule. The demographic global fallback uses shrunk rating averages, which explains why its ranking can differ from global count-based popularity.

These are results on one seeded split with incomplete relevance judgments. Fallback segments reflect model routing and can have different activity and relevance distributions. The comparison supports within-segment comparisons between rankers. It does not isolate the causal effect of having a demographic attribute. Leave the frozen implementations and scores intact. A future tuning experiment should use a separate user-disjoint validation set within training.

## Performance and validation

On the execution host, loading took 3.335 s and full-data preparation took 5.891 s. Eight end-to-end example requests averaged 26.948 ms. The input tables occupied approximately 472.25 MiB by pandas deep measurement, excluding temporary frames and model memory. Default holdout model preparation took 4.959 s and ranking evaluation took 0.880 s. Stricter preparation took 3.821 s and evaluation took 0.818 s. These are single-run measurements.

All 13 unit tests and all three fresh-kernel notebook audits passed. The full audit verified the persisted export and raw hashes again after executing the demographic notebook.

## Limitations

Free-text location is coarse even when its format is usable, and 40.17% of users have a missing cleaned age. Demographic matching is a cohort average with limited individual personalization. Exact-matching excludes ratings-only ISBNs from recommendations while retaining their interactions in the source export. The ranking depends on explicit support, so it cannot rank new items without ratings. Metadata-based methods and the future hybrid engine will address new-item cold start. There are no interaction timestamps, genres, or book descriptions. The evaluation describes a preliminary cold-user demographic baseline. Full model comparison belongs to Phase 09.

## Reproduce

```powershell
.venv/Scripts/python.exe -B -m pip check
$env:PYTHONIOENCODING = 'utf-8'
.venv/Scripts/python.exe -B tests/run_data_audit.py
.venv/Scripts/python.exe -B -m unittest discover -s tests -v
.venv/Scripts/python.exe -B tests/run_popularity_benchmark.py
```

The automated audit executes all notebooks in separate project kernels and validates the existing exports. The unit tests use standard-library unittest with small synthetic fixtures. [Phase 03 notebook](../notebooks/03_demographic_recommendation.ipynb)
