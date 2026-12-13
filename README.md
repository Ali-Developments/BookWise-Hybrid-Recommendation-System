# Hybrid Book Recommendation System

This academic project uses Book-Crossing to study demographic, knowledge-based, content-based, collaborative filtering, and matrix factorization methods. The current scope covers verified processed exports, demographic recommendation and benchmarking, and knowledge-based catalog recommendation. The [progress tracker](PROJECT_PROGRESS.md) records technical and learning status separately.

## Run in VS Code

Use Python 3.11.9 and the VS Code Python and Jupyter extensions. From the project root, install the pinned packages into the project environment if needed.

```powershell
.venv/Scripts/python.exe -m pip install -r requirements.txt
```

1. Open the Phase 01 notebook. Choose **Select Kernel → Python Environments** and select the interpreter ending in `.venv/Scripts/python.exe`.
2. Restart the kernel and select **Run All**. The first code cell prints the kernel executable and Python version.
3. Repeat with Phase 02. The default run tests a temporary CSV export and validates existing permanent outputs. The explicit `--export` audit option publishes a new export and refuses to overwrite existing CSVs or the manifest.
4. Open Phase 03 with the same kernel to run actual-data recommendations and the user-disjoint ranking evaluation.
5. Open Phase 04 to exercise metadata requirements, preferences, and no-interaction catalog items.

The automated audit starts independent Jupyter kernels using the same project executable. Phase 01 starts from the project root and Phase 02 starts from `notebooks/`, so both supported working directories are exercised.

```powershell
.venv/Scripts/python.exe -B tests/run_data_audit.py
.venv/Scripts/python.exe -B -m unittest discover -s tests -v
.venv/Scripts/python.exe -B tests/run_popularity_benchmark.py
```

## Project files

| File or directory | Purpose |
| --- | --- |
| `README.md` | Entry point and execution instructions. |
| `requirements.txt` | Direct data-analysis and kernel dependencies. |
| `.gitignore` | Excludes local environments, inputs and generated exports from Git. |
| `data/raw/` | The three original Book-Crossing CSV files. |
| `data/processed/` | Approved, validated CSVs and the export manifest. |
| [Data dictionary](data/DATA_DICTIONARY.md) | Raw and preview field definitions and types. |
| [Phase 01 notebook](notebooks/01_data_understanding.ipynb) | Source schema, quality, and reference inspection. |
| [Phase 02 notebook](notebooks/02_data_preprocessing_eda.ipynb) | Cleaned analytical fields, sparsity audit, EDA, and permanent export validation. |
| [Phase 03 notebook](notebooks/03_demographic_recommendation.ipynb) | Actual-data recommendations, cohort support, fallbacks, and holdout evaluation. |
| [Phase 04 notebook](notebooks/04_knowledge_based_recommendation.ipynb) | Catalog queries, preference examples, and verification for a book with zero interactions. |
| [Phase 01 report](reports/01_data_understanding.md) | Verified raw counts and source fingerprints. |
| [Phase 02 report](reports/02_preprocessing_preview.md) | Rule-by-rule evidence, limitations, and readiness assessment. |
| [Phase 03 report](reports/03_demographic_recommendation.md) | Scoring method, actual recommendations, evaluation metrics, and performance. |
| [Phase 04 report](reports/04_knowledge_based_recommendation.md) | Constraint semantics, examples, and validation. |
| [Technical audit](reports/phase_01_02_audit.md) | Execution evidence, findings, and approval checklist. |
| [Progress tracker](PROJECT_PROGRESS.md) | Phase status and review gates. |
| `tests/run_data_audit.py` | Strict CSV checks and fresh-kernel validation of Phases 01–04. |
| `tests/run_popularity_benchmark.py` | Training-only popularity comparison on the frozen Phase 03 holdout. |
| `tests/test_demographic.py` | Unit tests for grouping, scoring, fallback, and leakage controls. |
| `tests/test_knowledge_based.py` | Unit tests for constraints, preferences, missing metadata, and result order. |
| `src/recommenders/demographic.py` | Demographic model and user-disjoint evaluation. |
| `src/recommenders/knowledge_based.py` | Standalone metadata requirement and preference matching. |
