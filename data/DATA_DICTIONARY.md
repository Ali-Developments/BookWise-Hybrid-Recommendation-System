# Book-Crossing data dictionary

The source files are UTF-8 CSV with comma delimiters and double-quoted fields when needed. The notebooks load source fields as pandas `string` and interpret empty cells as missing. ISBNs and user identifiers use exact text equality.

## Books.csv

| Field | Meaning | Preview dtype |
| --- | --- | --- |
| ISBN | Source identifier for a book or edition. Leading zeros and case are preserved. | string |
| Book-Title | Title as recorded in the catalog. A title can occur on several ISBNs. | string |
| Book-Author | Author label from the catalog. | string |
| Year-Of-Publication | Source publication year as text. Includes zero and unexpected text. | string |
| Publisher | Publisher label from the catalog. A URL here flags possible misalignment. | string |
| Image-URL-S | Small cover-image URL. | string |
| Image-URL-M | Medium cover-image URL. | string |
| Image-URL-L | Large cover-image URL. | string |
| Publication-Year-Clean | Whole year in the provisional range 1450–2026. Other values are missing in this field only. | nullable Int64 |
| Publication-Year-Review-Required | True for nonempty, nonzero years that fail the provisional rule. Zero is counted separately as unknown. | bool |
| Metadata-Alignment-Suspect | True when Publisher begins with an HTTP(S) URL. | bool |

## Users.csv

| Field | Meaning | Preview dtype |
| --- | --- | --- |
| User-ID | Positive-integer identifier encoded as text. | string |
| Location | Original self-reported location as a single free-text field. | string |
| Age | Original age text, such as `18.0`, or missing. | string |
| Age-Clean | Whole age from 5 to 100 years under the provisional analytical rule, or missing. | nullable Int64 |

## Ratings.csv

| Field | Meaning | Preview dtype |
| --- | --- | --- |
| User-ID | Identifier of the user associated with the interaction. | string |
| ISBN | Source identifier of the item involved in the interaction. | string |
| Book-Rating | 0 for implicit feedback and 1–10 for explicit ratings. | Int64 |
| Feedback-Type | `implicit` or `explicit`, derived directly from Book-Rating. | string |
| User-Match-Status | True when the exact User-ID exists in Users.csv. | bool |
| Book-Match-Status | True when the exact ISBN exists in Books.csv. | bool |

The interaction key is the pair `(User-ID, ISBN)`. The source data includes no interaction timestamp, genre, category, or book-description field.

Processed filenames are `books_clean.csv`, `users_clean.csv`, and `ratings_clean.csv`. The export manifest records field order, types, row counts, fingerprints, and the UTC export timestamp. In Books, an original publication year of `0` identifies an unknown year separately from manual-review flags.
