# Phase 04 knowledge-based recommendation

The recommender takes explicit requirements and optional preferences and returns catalog books with match explanations. It loads the processed Books file only. The Phase 03 model and its tests are unchanged.

| Input | Behavior |
| --- | --- |
| Required author and publisher | Compare exact names after case folding and whitespace normalization. |
| Required title phrase | Match a literal substring using the same text normalization. |
| Publication bounds | Apply inclusive bounds to the approved cleaned year. An unknown year cannot satisfy a bound. |
| Preferred authors and publishers | Award one point for an author match and one point for a publisher match. Several alternatives in one field still count as one match. |
| Exact ISBN exclusions and top N | Exclude the listed strings, preserve leading zeros, and return at most the requested count. |

Required conditions combine with AND. Optional preferences order the remaining books by descending score, with ascending ISBN as the deterministic tie-breaker. A preference-only request must match at least one preference. Flagged misaligned records and records with no usable title are ineligible. Missing author and publisher values are returned as missing when those fields are optional. Unsatisfiable constraints return an empty result. There is no automatic constraint relaxation.

The notebook checks actual catalog requests, including author plus title phrase, publisher plus year range, a preference-based ranking, and an impossible query. It also tests that a real book with no interactions can be retrieved. The interaction file is read only for that last verification. A catalog match shows that a book meets the request; it gives no estimate of whether a reader will like it. Book-Crossing has no recorded knowledge-based requests, so the current evaluation checks factual requirement satisfaction and ranking behavior instead of reporting relevance metrics against fabricated preferences.

## Reproduce

```powershell
.venv/Scripts/python.exe -B -m pip check
.venv/Scripts/python.exe -B -m unittest discover -s tests -v
.venv/Scripts/python.exe -B tests/run_popularity_benchmark.py
$env:PYTHONIOENCODING = 'utf-8'
.venv/Scripts/python.exe -B tests/run_data_audit.py
```

The first three phases and Phase 04 run in separate fresh project kernels during the audit. [Phase 04 notebook](../notebooks/04_knowledge_based_recommendation.ipynb)
