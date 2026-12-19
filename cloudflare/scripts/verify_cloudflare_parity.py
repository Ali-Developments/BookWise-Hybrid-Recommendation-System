"""Verify BookWise Cloudflare Worker & Pages deployment parity against Python reference outputs."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import uuid

import httpx

ROOT = Path(__file__).resolve().parents[2]
PARITY_PATH = ROOT / "cloudflare" / "data" / "parity_cases.json"


def check(name: str, ok: bool, detail: str = "") -> bool:
    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {name}" + (f" -- {detail}" if detail else ""))
    return ok


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python verify_cloudflare_parity.py <API_BASE_URL> [PAGES_BASE_URL]")
        sys.exit(2)

    api_url = sys.argv[1].rstrip("/")
    pages_url = sys.argv[2].rstrip("/") if len(sys.argv) >= 3 else None
    parity = json.loads(PARITY_PATH.read_text(encoding="utf-8"))

    passed = 0
    total = 0

    def rec(name: str, ok: bool, detail: str = "") -> None:
        nonlocal passed, total
        total += 1
        if check(name, ok, detail):
            passed += 1

    with httpx.Client(timeout=30.0) as client:
        # 1. Health endpoints
        r = client.get(f"{api_url}/health")
        rec("GET /health", r.status_code == 200 and r.json().get("status") == "ok", f"status={r.status_code}")

        r = client.get(f"{api_url}/health/ready")
        rec("GET /health/ready", r.status_code == 200 and r.json().get("status") == "ready", f"status={r.status_code}")

        # 2. System info
        r = client.get(f"{api_url}/api/v1/system/info")
        info = r.json() if r.status_code == 200 else {}
        rec(
            "GET /api/v1/system/info",
            r.status_code == 200 and info.get("catalog_size", 0) >= 18000 and info.get("rrf_k") == 60,
            f"catalog={info.get('catalog_size')}, source={info.get('source_catalog_size')}, runtime={info.get('runtime')}",
        )

        # 3. Exact MF rating prediction parity (reader 8, ISBN 0002005018)
        ref_pred = parity["predict_rating_8_0002005018"]["rating"]
        r = client.post(f"{api_url}/api/v1/predictions/rating", json={"user_id": 8, "isbn": "0002005018"})
        got_pred = r.json().get("rating") if r.status_code == 200 else None
        diff = abs(got_pred - ref_pred) if got_pred is not None else 999.0
        rec(
            "MF predict_rating parity (8, 0002005018)",
            r.status_code == 200 and diff < 0.005,
            f"worker={got_pred:.6f}, python={ref_pred:.6f}, abs_diff={diff:.6f}" if got_pred is not None else f"status={r.status_code} {r.text}",
        )

        # 4. Hybrid S1 reader 8 parity
        ref_s1 = [it["isbn"] for it in parity["hybrid_s1_reader_8"]["items"]]
        r = client.post(f"{api_url}/api/v1/recommendations/hybrid", json={"user_id": 8, "top_n": 5})
        got_s1 = [it["isbn"] for it in r.json().get("items", [])] if r.status_code == 200 else []
        rec(
            "Hybrid S1 reader 8 exact top-5 parity",
            r.status_code == 200 and r.json().get("scenario") == "S1_existing_user" and got_s1 == ref_s1,
            f"worker={got_s1} vs python={ref_s1}",
        )

        # 5. Hybrid S1 with exclusion
        r = client.post(
            f"{api_url}/api/v1/recommendations/hybrid",
            json={"user_id": 8, "exclude_isbns": ["0020811853"], "top_n": 5},
        )
        got_excl = [it["isbn"] for it in r.json().get("items", [])] if r.status_code == 200 else []
        rec(
            "Hybrid S1 reader 8 excludes 0020811853",
            r.status_code == 200 and len(got_excl) == 5 and "0020811853" not in got_excl,
            f"items={got_excl}",
        )

        # 6. Hybrid S3 anonymous cold-start
        r = client.post(f"{api_url}/api/v1/recommendations/hybrid", json={"top_n": 5})
        body = r.json() if r.status_code == 200 else {}
        rec(
            "Hybrid S3 anonymous cold-start",
            r.status_code == 200 and body.get("scenario") == "S3_new_user_without_demographics" and len(body.get("items", [])) == 5,
            f"scenario={body.get('scenario')}, count={len(body.get('items', []))}",
        )

        # 7. Hybrid S2 demographics
        r = client.post(
            f"{api_url}/api/v1/recommendations/hybrid",
            json={"age": 25, "location": "chicago, illinois, usa", "top_n": 5},
        )
        body = r.json() if r.status_code == 200 else {}
        rec(
            "Hybrid S2 demographics (age=25, Chicago)",
            r.status_code == 200 and body.get("scenario") == "S2_new_user_demographics" and len(body.get("items", [])) == 5,
            f"scenario={body.get('scenario')}, top={[i['isbn'] for i in body.get('items', [])]}",
        )

        # 8. Hybrid S7 seed ISBN (content-based)
        ref_s7 = [it["isbn"] for it in parity["hybrid_s7_seed_044990671X"]["items"]]
        r = client.post(f"{api_url}/api/v1/recommendations/hybrid", json={"query_isbn": "044990671X", "top_n": 5})
        got_s7 = [it["isbn"] for it in r.json().get("items", [])] if r.status_code == 200 else []
        overlap_s7 = len(set(got_s7) & set(ref_s7))
        rec(
            "Hybrid S7 seed 044990671X (content-based)",
            r.status_code == 200 and r.json().get("scenario") == "S7_new_book" and len(got_s7) == 5,
            f"overlap={overlap_s7}/5, worker={got_s7}, python={ref_s7}",
        )

        # 9. Hybrid S4 liked books (item-based CF)
        r = client.post(
            f"{api_url}/api/v1/recommendations/hybrid",
            json={"history": {"0002005018": 5, "0060973129": 4}, "top_n": 5},
        )
        body = r.json() if r.status_code == 200 else {}
        rec(
            "Hybrid S4 liked books (item-based CF)",
            r.status_code == 200 and body.get("scenario") == "S4_liked_books" and len(body.get("items", [])) == 5,
            f"scenario={body.get('scenario')}, top={[i['isbn'] for i in body.get('items', [])]}",
        )

        # 10. Knowledge-based search & empty result
        r = client.post(
            f"{api_url}/api/v1/recommendations/knowledge-based",
            json={"constraints": {"author": "Agatha Christie"}, "top_n": 5},
        )
        body = r.json() if r.status_code == 200 else {}
        rec(
            "Knowledge-based Agatha Christie",
            r.status_code == 200 and len(body.get("items", [])) == 5,
            f"count={len(body.get('items', []))}",
        )

        r = client.post(
            f"{api_url}/api/v1/recommendations/knowledge-based",
            json={"constraints": {"author": "Definitely Not A Real Author ZZZ999"}, "top_n": 5},
        )
        body = r.json() if r.status_code == 200 else {}
        rec(
            "Knowledge-based impossible filter -> empty",
            r.status_code == 200 and body.get("items") == [] and body.get("reason") == "no_candidates",
            f"reason={body.get('reason')}",
        )

        # 11. Catalog browse & search
        r = client.get(f"{api_url}/api/v1/catalog/books", params={"q": "Agatha", "page": 1, "page_size": 5})
        body = r.json() if r.status_code == 200 else {}
        rec(
            "GET /api/v1/catalog/books search",
            r.status_code == 200 and body.get("total", 0) >= 100 and len(body.get("items", [])) == 5,
            f"total={body.get('total')}",
        )

        # 12. Full Auth + Persistence lifecycle
        email = f"cf-smoke-{uuid.uuid4().hex[:8]}@example.com"
        r = client.post(
            f"{api_url}/api/v1/auth/register",
            json={"full_name": "CF Parity Smoke", "email": email, "password": "TestPassword123!"},
        )
        reg = r.json() if r.status_code == 201 else {}
        token = reg.get("token")
        rec("POST /api/v1/auth/register", r.status_code == 201 and bool(token), f"status={r.status_code}")

        headers = {"Authorization": f"Bearer {token}"} if token else {}

        # Invalid rating rejected (0, 6, 10)
        for bad_r in (0, 6, 10):
            rr = client.post(f"{api_url}/api/v1/users/me/ratings", json={"isbn": "0002005018", "rating": bad_r}, headers=headers)
            rec(f"Reject invalid rating {bad_r}", rr.status_code == 422, f"status={rr.status_code}")

        # Valid 1-5 star rating persisted + auto-history
        rr = client.post(f"{api_url}/api/v1/users/me/ratings", json={"isbn": "0002005018", "rating": 5}, headers=headers)
        rec("POST /api/v1/users/me/ratings (5 stars)", rr.status_code == 200 and rr.json().get("rating") == 5, f"status={rr.status_code}")

        # Save preferences
        rp = client.put(f"{api_url}/api/v1/users/me/preferences", json={"author": "Agatha Christie"}, headers=headers)
        rec("PUT /api/v1/users/me/preferences", rp.status_code == 200 and rp.json().get("state") == "returning_user", f"status={rp.status_code}, state={rp.json().get('state') if rp.status_code == 200 else rp.text}")

        # Routed recommendations
        rrec = client.post(f"{api_url}/api/v1/users/me/recommendations", json={"top_n": 5}, headers=headers)
        rec(
            "POST /api/v1/users/me/recommendations (preferences)",
            rrec.status_code == 200 and rrec.json().get("method") == "knowledge" and len(rrec.json().get("items", [])) == 5,
            f"method={rrec.json().get('method') if rrec.status_code == 200 else rrec.status_code}",
        )

        # Verify /auth/me persisted everything
        rm = client.get(f"{api_url}/api/v1/auth/me", headers=headers)
        me = rm.json() if rm.status_code == 200 else {}
        rec(
            "GET /api/v1/auth/me persistence",
            rm.status_code == 200 and len(me.get("ratings", [])) == 1 and len(me.get("history", [])) == 1,
            f"ratings={len(me.get('ratings', []))}, history={len(me.get('history', []))}",
        )

        # Logout & verify rejected after logout
        rl = client.post(f"{api_url}/api/v1/auth/logout", headers=headers)
        rm2 = client.get(f"{api_url}/api/v1/auth/me", headers=headers)
        rec("POST /api/v1/auth/logout invalidates session", rl.status_code == 200 and rm2.status_code == 401, f"logout={rl.status_code}, me_after={rm2.status_code}")

        # Optional Pages frontend check
        if pages_url:
            for route in ("/", "/catalog", "/login"):
                pr = client.get(f"{pages_url}{route}", follow_redirects=True)
                rec(f"Pages SPA route {route}", pr.status_code == 200 and "<div id=\"root\">" in pr.text, f"status={pr.status_code}")

    print(f"\nSUMMARY: {passed}/{total} checks passed.")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()

