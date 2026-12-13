# Phase 01 data-understanding audit

## Source structure and integrity

All files were decoded as strict UTF-8 and parsed as comma-delimited CSV. The strict parser verified the listed field width for every record. The [data dictionary](../data/DATA_DICTIONARY.md) records every header. The [notebook](../notebooks/01_data_understanding.ipynb) displays the first five records and reports dimensions, source string dtypes, non-null counts, and textual and numeric descriptive statistics.

| File | Bytes | Records | Columns | SHA-256 |
| --- | ---: | ---: | ---: | --- |
| Books.csv | 73,293,635 | 271,360 | 8 | `8a406befc83452ab2dded8050dec47bccb6aa8110edb2512b62d8402f1a3d8dd` |
| Users.csv | 11,017,438 | 278,858 | 3 | `d82fe997ee9bfc455d0090b67d235694b82a9479d03e036665945ac9d30981bc` |
| Ratings.csv | 22,633,892 | 1,149,780 | 3 | `fbb819408aa8d42e7675200b26d48d66660b6e712bbd82585e5b564053d29de9` |

| Table | Key and distinct count | Exact row duplicates | Repeated keys beyond the first | Missing identifiers |
| --- | --- | ---: | ---: | ---: |
| Books | ISBN, 271,360 | 0 | 0 | 0 |
| Users | User-ID, 278,858 | 0 | 0 | 0 |
| Ratings | User-ID and ISBN, 1,149,780 pairs | 0 | 0 | 0 |

The ratings span 105,283 distinct users and 340,556 distinct ISBNs. Book titles have 242,135 distinct values. The catalog contains zero empty titles, one empty author, two empty publishers, and three empty large image URLs. Three records contain publisher-like text in the year field and image URLs in Publisher. Their field counts pass CSV validation, but their metadata alignment is suspect. The year distribution contains 4,618 zeros, three unparseable years, two positive years before 1450, and 11 years after the 2026 reference year.

There are 110,762 missing ages (39.72%). Among observed ages, 882 fall below 5 and 366 exceed 100. Location has zero empty source cells. Of 278,858 users, 277,348 have three comma-separated components, 1,510 have a different count, and 18,286 have at least one empty or placeholder component. Those location diagnostics can overlap. A component count alone provides no geographic validation.

## Referential integrity

| Missing reference | Affected interactions | Distinct ISBNs across affected rows | Affected users | Share of all interactions |
| --- | ---: | ---: | ---: | ---: |
| User | 0 | 0 | 0 | 0.00% |
| Catalog ISBN | 118,644 | 70,405 | 28,780 | 10.32% |

There are 173,575 user records and 1,209 catalog ISBNs with zero interactions. Exact-match joins account for these counts. The Phase 02 report quantifies the formatting trial and compares the active ratings matrix with full registered-user and catalog dimensions. [Phase 02 report](02_preprocessing_preview.md)

## Rating distribution

| Score | Count | Score | Count |
| ---: | ---: | ---: | ---: |
| 0 | 716,109 | 6 | 36,924 |
| 1 | 1,770 | 7 | 76,457 |
| 2 | 2,759 | 8 | 103,736 |
| 3 | 5,996 | 9 | 67,541 |
| 4 | 8,904 | 10 | 78,610 |
| 5 | 50,974 | | |

There are 433,671 explicit ratings and zero missing or invalid rating values. The explicit-only mean is 7.60. Zero identifies implicit feedback and is excluded from explicit rating summaries. Sparse activity and incomplete catalog references affect which users and books can be included in later evaluation.
