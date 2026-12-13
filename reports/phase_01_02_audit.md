# Formal audit of Book-Crossing Phases 01 and 02

## 1. Workspace and environment

**PASS** — The project contains the existing VS Code configuration, isolated .venv, data directories, both notebooks, reports, source module directories, and the audit tests. The VS Code Jupyter extension is installed. Python 3.11.9 is available at `.venv/Scripts/python.exe`. The unactivated terminal resolves to system Python, so use the explicit project executable or verify the displayed kernel path. Both notebook loaders verify the project environment.

The original environment contained pip and setuptools. The prior direct package pins did not resolve in the initial restricted install attempt. The dependencies were installed from PyPI in .venv only after approval. The verified versions are pandas 2.3.3, NumPy 2.2.6, Matplotlib 3.10.8, Seaborn 0.13.2, ipykernel 6.31.0, and jupyter-client 8.10.0. Project pip check reported no broken requirements.

## 2. Phase 01 data understanding

**PASS** — Strict CSV checks confirmed the UTF-8 encoding, comma separator, header schema, record widths, file sizes, and SHA-256 fingerprints. The exact row counts are 271,360 books, 278,858 users, and 1,149,780 interactions. Full-row and key duplication were measured separately and both counts were zero. All interaction User-IDs matched a user.

**WARNING** — Exact catalog matching leaves 118,644 interactions from 28,780 users and 70,405 ISBNs without a catalog reference (10.32% of interactions). Retain those interactions and use separate eligibility rules for catalog-dependent and behavior-only analyses. The [Phase 01 report](01_data_understanding.md) contains raw fingerprints, quality counts, and explicit rating frequencies.

## 3. Phase 02 preprocessing and EDA

The verified permanent exports preserve original age, publication year, location, ISBN, user keys, and row counts. They add cleaned age and year fields, separate year-review and metadata alignment flags, a feedback type, and exact-match flags. The ISBN normalization trial supplies audit evidence. Production joins use source identifiers. The EDA reports interaction, age, location, publication-year, and metadata distributions, with six labeled plots across four figures.

**WARNING** — The approved provisional screening thresholds affect 1,248 observed ages and 4,634 publication-year values. There are 16 years requiring manual review, three of which also show likely field misalignment. The ISBN trial gains only three matching interactions while making 13,835 interactions ambiguous. Exact joins avoid those ambiguous matches. [Phase 02 evidence and readiness](02_preprocessing_preview.md)

## 4. Corrections

The audit converted project prose to English and added a progress tracker. The notebooks now verify the project kernel, separate source values from candidate fields, count reference failures by both rows and keys, distinguish full-row duplication from repeated interaction keys, quantify location and ISBN formatting risks, and display the complete raw year frequency distribution. A fixed 2026 audit year makes results reproducible. The export comparison validates reconstructed types and values. The test suite verifies CSV structure, source hashes, preview integrity, figures, and refusal to overwrite existing exports.

## 5. Execution and validation

**PASS** — The export audit ran Phase 01's four code cells and Phase 02's ten code cells with separate fresh Jupyter kernels using `.venv/Scripts/python.exe` (Python 3.11.9). Phase 02 produced four inline figures. The audit verified matrix counts, original values, schema, join flags, and row counts. The temporary and permanent CSV round-trips passed, and the existing-output test preserved its sentinel. The three raw SHA-256 hashes matched before and after the run. [Export manifest](../data/processed/export_manifest.json)

```powershell
.venv/Scripts/python.exe -B -m pip check
$env:PYTHONIOENCODING = 'utf-8'
.venv/Scripts/python.exe -B tests/run_data_audit.py --export
.venv/Scripts/python.exe -B tests/run_data_audit.py
```

The export option records the command that created the permanent outputs. Use the default audit command for subsequent read-only validation. The earlier audit also verified VS Code **Run All** with the project Python 3.11.9 kernel.

## 6. Dataset and algorithm readiness

**WARNING** — Age is missing in 39.72% of raw user rows, location has 18,286 rows with blank or placeholder components, and the source has no validated demographic fields beyond age and location text. A demographic baseline is only suitable for eligible cohorts with an explicit fallback. Author, publisher, and credible year support constrained queries. Title and creator labels support a lightweight content baseline. Genre, category, and descriptions are unavailable and may warrant reviewed enrichment later.

**WARNING** — The active matrix uses 105,283 users and 340,556 ISBNs, giving 35,854,757,348 possible cells. Its 1,149,780 unique pairs give 0.003206771% density and 99.996793229% sparsity. The full registered-user by catalog ISBN matrix uses 278,858 users and 271,360 ISBNs, with 1,031,136 exact-match pairs over 75,670,906,880 possible cells. It is 0.001362658% dense and 99.998637342% sparse. There are 59,166 active users with one interaction. Use sparse representations and report warm and cold cases separately. The logs have no timestamps, so use seeded per-user warm-start holdouts and separate user- and item-disjoint cold-start evaluations. Compute learned statistics from training data and report coverage. [All matrix populations](02_preprocessing_preview.md)

## 7. Approved rules and review gate

| Rule | Implementation in the review run |
| --- | --- |
| Age | Preserve original ages and all rows. Use 5–100 whole years in `Age-Clean`. Use stated preferences when available and a global non-demographic fallback otherwise for unknown ages. |
| Publication year | Preserve original years and all books. Use 1450–2026 in `Publication-Year-Clean`. Flag suspicious values for manual review and count zero as unknown. |
| ISBN | Preserve original strings and join by exact match. Retain unmatched interactions with match flags. |
| Location | Preserve original free text. Formatting diagnostics write no normalized location field. |
| Feedback | Keep 716,109 zero-valued implicit events and 433,671 explicit ratings separate. Zero identifies an implicit interaction. |

**PASS** — The project owner authorized permanent export. Phase 02 exported and validated all three tables before Phase 03 implementation began. User study remains pending for Phases 01 and 02.
