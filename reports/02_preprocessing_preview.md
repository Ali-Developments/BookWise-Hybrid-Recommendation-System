# Phase 02 preprocessing and readiness audit

## Permanent export validation

The approved export ran at 20:33:58 UTC on 13 December 2026. The manifest records the exact UTC timestamp, processing schema, source and output checksums, and transformations.

| Permanent file | Input rows | Output rows | Columns |
| --- | ---: | ---: | ---: |
| `books_clean.csv` | 271,360 | 271,360 | 11 |
| `users_clean.csv` | 278,858 | 278,858 | 4 |
| `ratings_clean.csv` | 1,149,780 | 1,149,780 | 6 |

The fresh-kernel audit checked column order and dtype, compared every reloaded field with the prepared frame, verified both exact join flags and feedback labels, and rechecked the raw SHA-256 values. All tests passed. [Export manifest](../data/processed/export_manifest.json)

## Cleaning decisions and measured effects

The review run retains 271,360 Books rows, 278,858 Users rows, and 1,149,780 Ratings rows. Missing or duplicate keys and invalid ratings stop execution for review. Whitespace-only titles, authors, and publishers would become missing. The current catalog has zero such values. Location text is preserved exactly.

### Age

The source has 110,762 missing ages (39.72%). There are 882 ages below 5, 366 above 100, and zero unparseable or fractional ages in the tested range. The approved provisional `Age-Clean` field keeps 166,848 ages and leaves 112,010 missing (40.17%). Among accepted ages, the median is 32 and the middle 50% spans 24–44. The bounds are practical screening choices for demographic cohorts. The source provides no independent age verification. Preserve original ages and every user and interaction. For unknown cleaned ages, use stated preferences when available, with a global non-demographic fallback otherwise. Age imputation is outside this rule.

### Publication year and other book metadata

The notebook prints the complete source year frequency table. The source has zero empty year cells. The provisional `Publication-Year-Clean` field leaves 4,634 values unavailable and retains 266,726. The middle 50% of accepted years spans 1989–2000. The reference year is fixed at 2026 so the audit is reproducible. `Publication-Year-Review-Required` flags 16 rows, including the three with likely field misalignment. The 4,618 zero markers are tracked separately as unknown. The original year and every book row are retained.

| Category | Rows | Interpretation and cleaned-field treatment |
| --- | ---: | --- |
| Source year missing | 0 | An empty field would remain missing. |
| Year equals zero | 4,618 | Likely unknown-year marker. Leave the cleaned field missing. |
| Publisher text in the year field | 3 | Likely field misalignment. Retain the raw row and flag it for verification. |
| Positive year before 1450 | 2 | The titles and publisher labels for 1376 and 1378 suggest that a different calendar convention is worth investigating. A historical date or entry error is also possible. Withhold both from year-based filtering until verified. |
| Year after 2026 | 11 | A future date could represent advance publication metadata or a bad entry. Preserve it in the source year field and leave the cleaned field missing. |

Raw missing metadata counts are zero titles, one author, two publishers, and three large image URLs. The three alignment-suspect rows also contain URLs where publisher labels should appear. The preview flags them and omits their author and publisher values from those frequency rankings while retaining their catalog records. After this flag, the visualization shows 3 unavailable or suspect titles, 4 authors, 5 publishers, and 4,634 unavailable cleaned years. Title and author support content features and explicit user constraints. Publisher and year support constraints and can serve as optional content features. Behavior-only methods use interaction keys and signals. Catalog metadata still matters when translating model results into items a reader can browse.

### ISBN and matching experiment

Leading zeros, case, whitespace, and the original text are preserved. Format-only diagnostics identified 529 catalog rows and 10,798 interactions outside the simple uppercase ISBN-10 or numeric ISBN-13 pattern. The shape check does not test checksums or establish that an identifier refers to a particular edition.

| Diagnostic | Books rows | Ratings rows |
| --- | ---: | ---: |
| Outer whitespace | 1 | 14 |
| Terminal lowercase x after trimming an ISBN-10 shape | 411 | 588 |
| Internal whitespace after trimming | 2 | 41 |
| Hyphen present | 0 | 1 |
| Collision groups across distinct originals after the candidate rule | 315 | 341 |

The trial trims outer whitespace and uppercases a terminal `x` only when preceded by nine digits. It gains 3 matching interactions across 2 previously unmatched ISBN strings and loses zero exact matches. The hypothetical catalog join has 13,835 rating rows that could match more than one catalog record. Because the potential gain is small and the join becomes ambiguous, use exact original ISBN values for current exports and retain the trial as an audit only. Credible ISBN repair later would require edition evidence and a reviewed mapping.

### Unmatched interactions and feedback

The boolean `User-Match-Status` and `Book-Match-Status` flags define reproducible subsets. A filter on both flags gives 1,031,136 matched interactions. The complementary subset has 118,644 rows, all involving a known user and an unmatched catalog ISBN. Keeping the full interaction table allows behavior-only analyses on all observed identifiers. Collaborative filtering and matrix factorization can learn from those observations if their training policy explicitly allows it, but an unlisted item cannot be returned as a fully described catalog result. Content-based and knowledge-based matching need usable catalog metadata and therefore require a catalog match.

Keep 716,109 implicit and 433,671 explicit observations with their original values and a feedback label. Rating prediction should use explicit 1–10 judgments. A separate positive-only ranking experiment could use implicit observations under a stated sampling and evaluation protocol. Zero does not provide a negative preference, and an unobserved user–book pair has no known label.

### Location

There are 0 empty location cells, 18,286 rows with at least one blank or placeholder component (6.56%), and 1,510 with other than three comma-separated components. Format-only trimming and case folding reduces distinct labels from 57,339 to 57,316. It does not resolve geographic ambiguity, inconsistent granularity, or free-text aliases. Keep source locations and avoid automatic country or region inference during this audit.

## EDA and recommendation readiness

The busiest user had 13,602 interactions. The most frequently interacted-with ISBN, `0971880107`, had 2,502. Counts include both feedback types. There are 173,575 recorded users and 1,209 catalog ISBNs with no interactions. The notebook reports rating frequencies, user and item activity rankings, age anomalies and locations, author and publisher frequencies, and six labeled plots across four figures.

| Population | Unique users | Unique books (ISBNs) | Unique pairs | Possible cells | Density | Sparsity | Dense float32 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Active, all interactions | 105,283 | 340,556 | 1,149,780 | 35,854,757,348 | 0.003206771% | 99.996793229% | 133.57 GiB |
| Active, explicit only | 77,805 | 185,973 | 433,671 | 14,469,629,265 | 0.002997112% | 99.997002888% | 53.90 GiB |
| Active, catalog matched | 92,106 | 270,151 | 1,031,136 | 24,882,528,006 | 0.004144016% | 99.995855984% | 92.69 GiB |
| Full users and catalog | 278,858 | 271,360 | 1,031,136 | 75,670,906,880 | 0.001362658% | 99.998637342% | 281.90 GiB |
| Full users and catalog/ratings ISBN union | 278,858 | 341,765 | 1,149,780 | 95,303,904,370 | 0.001206435% | 99.998793565% | 355.03 GiB |

Possible cells equal unique users multiplied by unique ISBNs. Density equals 100 times unique observed pairs divided by possible cells. Sparsity equals 100% minus density. The previously reported 99.9968% describes the **active** matrix using all observed pairs from Ratings, including zero-valued interactions and ISBNs absent from Books. With all registered users and only catalog ISBNs, the numerator is restricted to the 1,031,136 exact-match interactions. The full union universe includes all catalog ISBNs plus the 70,405 ratings-only ISBNs, so it retains all observed pairs.

There are 59,166 active users and 197,045 active ISBNs with exactly one interaction. Dense memory is four bytes per potential pair and excludes overhead. Use observed entries or a sparse representation for later experiments.

| Approach | Readiness and limitations |
| --- | --- |
| Demographic | Age is usable for a subset after a reviewed cohort policy. Location is too ambiguous for unsupervised geographic grouping without validation. Use a documented global or preference-based fallback when demographic attributes are missing or unreliable. |
| Knowledge-based | Author, publisher and credible year can support user constraints. Title is available for lookup. Genre, category and description are unavailable. |
| Content-based | Titles, author labels and publishers support a lightweight metadata baseline. They provide limited subject and semantic information. Descriptions or reviewed genre metadata may be useful later if richer similarity is required. |
| Collaborative filtering | Interaction volume supports experiments, with very sparse overlap and many singletons. Evaluate catalog coverage and keep cold users and items visible in the reporting. |
| Matrix factorization | Observed-entry training is feasible in principle. Dense allocation is impractical. Select an explicit-rating objective or an implicit-feedback objective with an appropriate confidence treatment. Report them separately. |

## Evaluation readiness

The files contain no interaction timestamps, so a chronological holdout cannot be reconstructed. For warm-start explicit evaluation, use a seeded per-user holdout with enough training and test activity, document the minimum thresholds, and report how many users and ISBNs remain. Compute frequency thresholds, model features learned from interactions, popularity statistics, and any tuning decisions from training data only. Verify warm test items are represented in training and report cold or excluded items separately. Use cross-validation or a validation split for model selection and preserve the final test split.

Use separate user-disjoint and item-disjoint holdouts to measure new-user and new-item scenarios. Report test cases with minimal history as sparse or cold-start cases, rather than forcing a warm-start interpretation. For ranking, choose negatives or unobserved candidates with a documented protocol and keep held-out positives out of negative sampling. Report the coverage of the catalog candidate set and the number of evaluated users and items. These are design recommendations for later evaluation.
