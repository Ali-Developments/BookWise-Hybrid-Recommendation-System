"""Start Uvicorn on an ephemeral loopback port with the real processed data."""

from concurrent.futures import ThreadPoolExecutor
import csv
from pathlib import Path
import socket
import sys
from threading import Thread
from time import monotonic, sleep

import httpx
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.api.main import create_app
from src.api.config import Settings


def reader_evidence(service, returned):
    """Verify the previously reported ISBNs and same-title editions for reader 8."""
    settings = Settings.from_environment()
    reported = {"0020811853", "0684815109", "0836213319", "0743454529", "1551665107"}
    with (settings.processed_dir / "ratings_clean.csv").open(encoding="utf-8", newline="") as handle:
        history = {row["ISBN"]: int(row["Book-Rating"]) for row in csv.DictReader(handle)
                   if row["User-ID"] == "8"}
    assert set(history) == service.history[8]
    print("Reader 8 explicit/implicit:", sum(value > 0 for value in history.values()),
          sum(value == 0 for value in history.values()))
    components = service.hybrid.components
    histories = {
        "processed": set(history),
        "content profile": set(components["collaborative"].user_history(8)),
        "explicit MF": set(service.rating_model.user_history(8)),
        "demographic": set(components["demographic"].history.loc[["8"]]),
    }
    for isbn in sorted(reported | set(returned)):
        evidence = {source: isbn in values for source, values in histories.items()}
        assert isbn in service.isbns and not any(evidence.values())
        print("ISBN history evidence:", isbn, evidence)
    titles = {"where you'll find me: and other stories", "jane doe"}
    with (settings.processed_dir / "books_clean.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["Book-Title"].strip().casefold() in titles and row["ISBN"] in reported | set(history):
                print("Edition evidence:", row["ISBN"], row["Book-Title"], row["Book-Author"],
                      row["Publisher"], row["Publication-Year-Clean"], "rating:", history.get(row["ISBN"]))


def main():
    # Portable: run with the project's Python environment (any venv/interpreter is fine).
    # Avoid hardcoded machine-specific paths; just ensure we're running from this repo.
    assert (ROOT / "src" / "api" / "main.py").exists()
    app = create_app()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        start = monotonic()
        thread.start()
        try:
            deadline = start + 240
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(.1)
            assert server.started, "Uvicorn did not start within the smoke-test budget."
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30, trust_env=False) as client:
                def request(method, path, **kwargs):
                    response = client.request(method, path, **kwargs)
                    response.raise_for_status()
                    return response

                print(f"Server ready in {monotonic() - start:.2f} s on loopback.")
                assert request("GET", "/health").json() == {"status": "ok"}
                assert request("GET", "/health/ready").json() == {"status": "ready"}
                info = request("GET", "/api/v1/system/info").json()
                assert info["rating_prediction"] and info["catalog_size"] > 0
                print("System information:", info)
                assert "Swagger UI" in request("GET", "/docs").text
                assert len(request("GET", "/openapi.json").json()["paths"]) == 16
                warm = {"user_id": 8, "top_n": 5}
                seed = {"query_isbn": "0002005018", "top_n": 5}

                def hybrid(payload):
                    return request("POST", "/api/v1/recommendations/hybrid", json=payload).json()

                originals = [hybrid(warm), hybrid(seed)]
                assert all(result["items"] for result in originals)
                with ThreadPoolExecutor(4) as pool:
                    concurrent = list(pool.map(hybrid, [warm, seed, warm, seed]))
                assert concurrent == originals * 2
                seen = app.state.service.history[8]
                returned = [row["isbn"] for row in originals[0]["items"]]
                assert seen.isdisjoint(returned) and set(returned) <= app.state.service.isbns
                print("Hybrid user 8 returned unseen ISBNs:", returned)
                reader_evidence(app.state.service, returned)
                for row in originals[0]["items"]:
                    print("Hybrid explanation:", row["isbn"], row["explanation"])
                knowledge = request("POST", "/api/v1/recommendations/knowledge-based",
                                    json={"user_id": 8, "constraints": {"author": "Agatha Christie"},
                                          "top_n": 3}).json()
                assert knowledge["items"] and all(row["author"] == "Agatha Christie" for row in knowledge["items"])
                assert {row["isbn"] for row in knowledge["items"]} <= app.state.service.isbns
                assert seen.isdisjoint(row["isbn"] for row in knowledge["items"])
                print("Knowledge ISBNs:", [row["isbn"] for row in knowledge["items"]])
                invalid = client.post("/api/v1/recommendations/knowledge-based", json={"constraints": {}})
                assert invalid.status_code == 422 and invalid.json()["error"]["code"] == "invalid_request"
                print("Invalid knowledge request:", invalid.status_code, invalid.json())
                prediction = request("POST", "/api/v1/predictions/rating",
                                     json={"user_id": 8, "isbn": "0002005018"}).json()
                # Internal explicit-rating model score stays on the dataset 1-10 scale.
                assert 1 <= prediction["rating"] <= 10
                assert prediction["rating"] == app.state.service.rating_model.predict_rating(8, "0002005018")
                print("Rating prediction (internal 1-10 model score):", prediction)

                # Catalog browsing (Phase 2)
                catalog = request("GET", "/api/v1/catalog/books", params={"page": 1, "page_size": 5}).json()
                assert catalog["total"] > 100000 and len(catalog["items"]) == 5
                assert all("cover_url" in item and "title" in item for item in catalog["items"])
                search = request("GET", "/api/v1/catalog/books", params={"q": "Clara Callan", "page_size": 5}).json()
                assert any(item["isbn"] == "0002005018" for item in search["items"])
                print("Catalog browse total:", catalog["total"], "search hits:", search["total"])
                unavailable = client.post("/api/v1/predictions/rating", json={"user_id": 2147483647,
                                                                            "isbn": "0002005018"})
                assert unavailable.status_code == 404 and unavailable.json()["error"]["code"] == "unknown_user"
                print("Unknown prediction reader:", unavailable.status_code, unavailable.json())
        finally:
            server.should_exit = True
            thread.join(timeout=30)
            assert not thread.is_alive(), "Uvicorn did not shut down."


if __name__ == "__main__":
    main()
