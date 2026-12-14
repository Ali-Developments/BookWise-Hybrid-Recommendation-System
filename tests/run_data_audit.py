"""Verify raw CSV structure and execute both notebooks using fresh project kernels."""

import csv
import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
SOURCES = {
    "Books.csv": (
        73_293_635, 271_360,
        ("ISBN", "Book-Title", "Book-Author", "Year-Of-Publication", "Publisher",
         "Image-URL-S", "Image-URL-M", "Image-URL-L"),
        "8a406befc83452ab2dded8050dec47bccb6aa8110edb2512b62d8402f1a3d8dd",
    ),
    "Users.csv": (
        11_017_438, 278_858, ("User-ID", "Location", "Age"),
        "d82fe997ee9bfc455d0090b67d235694b82a9479d03e036665945ac9d30981bc",
    ),
    "Ratings.csv": (
        22_633_892, 1_149_780, ("User-ID", "ISBN", "Book-Rating"),
        "fbb819408aa8d42e7675200b26d48d66660b6e712bbd82585e5b564053d29de9",
    ),
}


def verify_raw_files():
    """Check source identity, strict UTF-8 decoding, record widths, and schema."""
    for name, (size, count, header, digest) in SOURCES.items():
        path = RAW / name
        assert path.stat().st_size == size, name
        with path.open("rb") as source:
            assert hashlib.file_digest(source, "sha256").hexdigest() == digest, name
        with path.open(encoding="utf-8", newline="") as source:
            reader = csv.reader(source, strict=True)
            assert tuple(next(reader)) == header, name
            actual_count = 0
            for row in reader:
                assert len(row) == len(header), (name, reader.line_num)
                actual_count += 1
            assert actual_count == count, (name, actual_count)
        print(f"PASS {name}: {actual_count:,} records, shape and SHA-256 verified", flush=True)


def execute_cell(client, source, label):
    """Execute one cell and count its inline PNG figures."""
    request_id = client.execute(source, stop_on_error=True, allow_stdin=False)
    figures = 0
    while True:
        message = client.get_iopub_msg(timeout=600)
        if message["parent_header"].get("msg_id") != request_id:
            continue
        message_type = message["msg_type"]
        content = message["content"]
        if message_type == "error":
            raise AssertionError(f"{label}: {content['ename']}: {content['evalue']}")
        if message_type == "stream":
            print(content["text"], end="", flush=True)
        if message_type in {"display_data", "execute_result"}:
            data = content["data"]
            if "image/png" in data:
                figures += 1
            elif "text/plain" in data:
                print(data["text/plain"], flush=True)
        if message_type == "status" and content["execution_state"] == "idle":
            break
    assert client.get_shell_msg(timeout=15)["content"]["status"] == "ok", label
    return figures


def run_notebook(path, cwd, expected_figures, assertions, *, export=False):
    """Start a fresh project kernel and execute each code cell in document order."""
    from jupyter_client import KernelManager
    from jupyter_client.kernelspec import KernelSpecManager

    notebook = json.loads(path.read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix="book-audit-kernel-") as temp:
        folder = Path(temp)
        spec_dir = folder / "kernels" / "project"
        spec_dir.mkdir(parents=True)
        spec = {"argv": [str(PYTHON), "-B", "-m", "ipykernel_launcher",
                         "--HistoryManager.enabled=False", "-f", "{connection_file}"],
                "display_name": "Project audit", "language": "python"}
        (spec_dir / "kernel.json").write_text(json.dumps(spec), encoding="utf-8")
        specs = KernelSpecManager(kernel_dirs=[str(spec_dir.parent)], ensure_native_kernel=False)
        kernel = KernelManager(kernel_name="project", kernel_spec_manager=specs,
                               connection_file=str(folder / "connection.json"))
        env = dict(os.environ, IPYTHONDIR=str(folder / "ipython"),
                   JUPYTER_CONFIG_DIR=str(folder / "jupyter"),
                   MPLCONFIGDIR=str(folder / "matplotlib"),
                   BOOK_CROSSING_EXPORT="1" if export else "0")
        kernel.start_kernel(cwd=str(cwd), env=env)
        client = kernel.blocking_client()
        client.start_channels()
        try:
            client.wait_for_ready(timeout=60)
            execute_cell(client, f"import sys; from pathlib import Path; "
                         f"assert Path(sys.executable).resolve() == Path({str(PYTHON)!r}).resolve(); "
                         f"print(sys.executable)",
                         "Kernel interpreter")
            if expected_figures:
                execute_cell(client, "%matplotlib inline", "Inline figure setup")
            figures = 0
            code_cells = 0
            for cell in notebook["cells"]:
                if cell["cell_type"] == "code":
                    figures += execute_cell(client, "".join(cell["source"]), cell["id"])
                    code_cells += 1
            execute_cell(client, assertions, "Audit assertions")
            assert figures == expected_figures, (path.name, figures)
            print(f"PASS {path.name}: {code_cells} code cells, {figures} inline figures")
        finally:
            client.stop_channels()
            kernel.shutdown_kernel(now=True)


def main():
    """Audit both notebooks, optionally publishing the verified Phase 02 exports."""
    import argparse

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--export", action="store_true")
    parser.add_argument("--phase", action="append", type=int, choices=range(5, 10),
                        help="Run a later notebook instead of the default Phase 01–04 audit.")
    args = parser.parse_args()
    if args.export and args.phase:
        parser.error("--export and --phase are separate operations.")
    assert Path(sys.executable).resolve() == PYTHON.resolve(), "Use the project .venv."
    initial_outputs = set(PROCESSED.iterdir())
    verify_raw_files()
    if args.phase:
        for phase in args.phase:
            notebook, = (ROOT / "notebooks").glob(f"{phase:02d}_*.ipynb")
            run_notebook(notebook, ROOT / "notebooks", 0, "")
        verify_raw_files()
        assert set(PROCESSED.iterdir()) == initial_outputs
        return
    run_notebook(ROOT / "notebooks" / "01_data_understanding.ipynb", ROOT, 0, """
assert books.shape == (271360, 8) and users.shape == (278858, 3)
assert ratings.shape == (1149780, 3)
assert not ratings.duplicated().any()
assert not ratings.duplicated(["User-ID", "ISBN"]).any()
assert integrity["User-ID"]["Affected rows"] == 0
assert integrity["ISBN"]["Affected rows"] == 118644
assert integrity["ISBN"]["Distinct ISBNs in affected rows"] == 70405
assert integrity["ISBN"]["Affected users"] == 28780
assert numeric["Rating"].eq(0).sum() == 716109
assert numeric["Rating"].isin(range(1, 11)).sum() == 433671
""")
    run_notebook(ROOT / "notebooks" / "02_data_preprocessing_eda.ipynb",
                 ROOT / "notebooks", 4, """
assert clean_users["Age-Clean"].isna().sum() == 112010
assert clean_books["Publication-Year-Clean"].isna().sum() == 4634
assert clean_books["Publication-Year-Review-Required"].sum() == 16
assert clean_books.loc[clean_books["Publication-Year-Review-Required"],
                       "Publication-Year-Clean"].isna().all()
assert clean_books["Metadata-Alignment-Suspect"].sum() == 3
assert (~exact_join & candidate_join).sum() == 3
assert ambiguous_match.sum() == 13835
assert catalog_matched.sum() == 1031136
assert clean_books["ISBN"].iloc[0] == "0195153448"
expected_matrix_sizes = [
    (105283, 340556, 1149780, 35854757348),
    (77805, 185973, 433671, 14469629265),
    (92106, 270151, 1031136, 24882528006),
    (278858, 271360, 1031136, 75670906880),
    (278858, 341765, 1149780, 95303904370),
]
matrix_columns = ["Unique users", "Unique ISBNs", "Unique interactions", "Possible cells"]
assert list(matrix_table[matrix_columns].itertuples(index=False, name=None)) == expected_matrix_sizes
for (_, row), (_, _, interactions, cells) in zip(matrix_table.iterrows(), expected_matrix_sizes):
    assert np.isclose(row["Density (%)"], 100 * interactions / cells, rtol=0, atol=1e-12)
    assert np.isclose(row["Sparsity (%)"], 100 * (cells - interactions) / cells, rtol=0, atol=1e-12)
with TemporaryDirectory(prefix="book-audit-overwrite-") as temp:
    folder = Path(temp)
    sentinel = folder / "ratings_clean.csv"
    sentinel.write_text("existing output", encoding="utf-8")
    try:
        export_tables(folder)
    except FileExistsError:
        pass
    else:
        raise AssertionError("Export accepted an existing output.")
    assert sentinel.read_text(encoding="utf-8") == "existing output"
    assert list(folder.iterdir()) == [sentinel]
""", export=args.export)
    demographic_notebook = ROOT / "notebooks" / "03_demographic_recommendation.ipynb"
    if not args.export:
        run_notebook(demographic_notebook, ROOT / "notebooks", 0, """
assert len(examples) == 8 and all(examples.values())
assert examples["New user with both attributes"][0]["fallback_level"] == "age_location"
assert examples["New user with age only"][0]["fallback_level"] == "age"
assert examples["New user with location only"][0]["fallback_level"] == "location"
assert examples["New user with neither"][0]["fallback_level"] == "global"
assert examples["Small observed combined cohort"][0]["fallback_level"] == "age"
assert examples["Invalid age"][0]["fallback_level"] == "location"
assert examples["Placeholder location"][0]["fallback_level"] == "age"
assert evaluation_results["default"]["metric_users"] > 0
""")
        run_notebook(ROOT / "notebooks" / "04_knowledge_based_recommendation.ipynb",
                     ROOT / "notebooks", 0, """
assert len(model.catalog) > 270000
assert len(examples) == 5 and sum(bool(results) for results in examples.values()) == 4
assert cold["ISBN"] not in set(interaction_isbns)
assert all(len({result["isbn"] for result in results}) == len(results) <= 3
           for results in examples.values())
""")
    verify_raw_files()
    expected_outputs = initial_outputs.copy()
    if args.export:
        expected_outputs.update(PROCESSED / filename for filename in (
            "books_clean.csv", "users_clean.csv", "ratings_clean.csv", "export_manifest.json",
        ))
    assert set(PROCESSED.iterdir()) == expected_outputs
    print("PASS raw CSV files unchanged and processed output set verified")


if __name__ == "__main__":
    main()
