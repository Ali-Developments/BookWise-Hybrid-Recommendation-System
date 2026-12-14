# Phase 08 hybrid recommendation

The handover contained an untracked hybrid implementation and tests. The engine retains their request and response contract and combines existing recommenders through a scenario-specific candidate pool.

## Architecture

| Stage | Behavior |
| --- | --- |
| Routing | Knowledge request, seed ISBN, usable or unusable supplied history, known reader, incomplete reader profile, new demographic profile, or anonymous request. |
| Candidate generation | Use CF and matrix factorization where interaction evidence exists, content for an item or history profile, demographics for eligible cold profiles, and knowledge rules for explicit constraints. |
| Fusion | The default is weighted reciprocal rank fusion with `k=60` and equal configured weights. A source contributes its normalized weight divided by `60 + rank`. Borda and within-source min-max scoring are alternatives. |
| Output | Keep one row per ISBN with catalog title, author, fused score, contributing ranks, explanation and fallback flag. Equal fused scores break by contributing-source count and ISBN. |
| Hard constraints | Restrict both fused recommendations and popularity fill to the knowledge evaluator's allowed ISBNs. An unavailable evaluator yields an empty result. |
| Exclusions and fallback | Exclude interaction history and a supplied seed. If needed, append training-popularity items in provider order, flagging them individually. |

Raw scores are incomparable across source families, so the default uses ranks. Equal weights are a frozen reference configuration. Request routing and available candidates determine which sources participate. The engine preserves the meaning of stored zero-valued implicit touches when building a content profile and uses fitted reader parameters for known-reader requests without supplied history.

## Execution

The Phase 08 notebook uses the actual catalog and a bounded 15,000-row explicit sample to exercise existing-user, anonymous, constrained, and unrated-seed requests. The constraint request returned Agatha Christie titles and the existing-user list contained no training-history ISBNs. The unrated seed was `044990671X`, and its first result was `0805011102`, *Bronze Mirror*. Results were deterministic across repeated requests. Phase 09 provides the comparative holdout evidence. [Phase 08 notebook](../notebooks/08_hybrid_recommendation.ipynb)

## Limitations

RRF discards score magnitudes, and candidate truncation can lose useful items before fusion. The engine requires one compatible feedback variant per interaction family. Metadata-only cold eligibility does not establish relevance. Review-time latency depends on profile length, candidate pool size and which sources are active.
