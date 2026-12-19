"""Playwright end-to-end verification against the live BookWise Cloudflare deployment."""

from __future__ import annotations

import sys
import uuid

from playwright.sync_api import sync_playwright

FRONTEND_URL = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "https://bookwise.alimostafaalimahmoud.workers.dev"


def check(name: str, ok: bool, detail: str = "") -> bool:
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {detail}" if detail else ""))
    return ok


def main() -> None:
    email = f"cf-e2e-{uuid.uuid4().hex[:8]}@example.com"
    password = "TestPassword123!"
    console_errors: list[str] = []
    page_errors: list[str] = []
    failed_requests: list[str] = []

    passed = 0
    total = 0

    def rec(name: str, ok: bool, detail: str = "") -> None:
        nonlocal passed, total
        total += 1
        if check(name, ok, detail):
            passed += 1

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()

        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda err: page_errors.append(str(err)))
        page.on(
            "response",
            lambda res: failed_requests.append(f"{res.status} {res.url}")
            if res.status >= 400 and "/auth/me" not in res.url
            else None,
        )

        # 1. Landing / Login page
        page.goto(FRONTEND_URL, wait_until="networkidle", timeout=30_000)
        rec("Home loads over HTTPS", page.url.startswith("https://") and len(page.inner_text("body").strip()) > 20, page.url)

        # 2. Register through UI
        page.goto(f"{FRONTEND_URL}/signup", wait_until="networkidle", timeout=30_000)
        inputs = page.locator("form input")
        inputs.nth(0).fill("Cloudflare E2E User")
        inputs.nth(1).fill(email)
        inputs.nth(2).fill(password)
        with page.expect_response(lambda r: "/api/v1/auth/register" in r.url and r.request.method == "POST", timeout=20_000) as resp_info:
            page.locator("form button[type='submit']").click()
        reg_resp = resp_info.value
        rec("UI registration succeeds", reg_resp.status == 201, f"status={reg_resp.status}")
        page.wait_for_load_state("networkidle", timeout=20_000)

        # 3. Catalog browse & search
        page.goto(f"{FRONTEND_URL}/catalog", wait_until="networkidle", timeout=30_000)
        search_box = page.locator("#catalog-q")
        search_box.fill("Agatha Christie")
        with page.expect_response(lambda r: "/api/v1/catalog/books" in r.url, timeout=20_000) as cat_info:
            page.locator("form[role='search'] button[type='submit']").click()
        cat_resp = cat_info.value
        page.wait_for_timeout(800)
        cat_text = page.inner_text("body")
        rec(
            "Catalog search returns Agatha Christie",
            cat_resp.status == 200 and ("Agatha" in cat_text or "Christie" in cat_text),
            f"status={cat_resp.status}",
        )

        # 4. Submit 5-star rating from Catalog
        star_ctrl = page.locator(".catalog-rate").first.locator("input[type='radio'][value='5'], button[aria-label*='5' i]").first
        if star_ctrl.count() > 0:
            star_ctrl.click()
            rate_btn = page.locator(".catalog-rate").first.locator("button:has-text('Rate')")
            with page.expect_response(lambda r: "/api/v1/users/me/ratings" in r.url and r.request.method == "POST", timeout=20_000) as rate_info:
                rate_btn.click()
            rate_resp = rate_info.value
            rec("5-star rating submission from UI", rate_resp.status == 200, f"status={rate_resp.status}")
        else:
            rec("5-star rating control visible", False, "No 5-star control found inside .catalog-rate")

        # 5. History page check (Phase 3 regression)
        page.goto(f"{FRONTEND_URL}/history", wait_until="networkidle", timeout=30_000)
        page.wait_for_timeout(600)
        hist_text = page.inner_text("body")
        rec("History page renders rated book", "Agatha" in hist_text or "Christie" in hist_text or "5" in hist_text, f"len={len(hist_text)}")

        # 6. Recommendations page
        page.goto(f"{FRONTEND_URL}/recommend", wait_until="networkidle", timeout=30_000)
        page.wait_for_timeout(1200)
        rec_text = page.inner_text("body")
        rec("Recommendations page renders content", len(rec_text.strip()) > 80 and "error" not in rec_text.lower()[:200], f"len={len(rec_text)}")

        # 7. Profile page
        page.goto(f"{FRONTEND_URL}/profile", wait_until="networkidle", timeout=30_000)
        page.wait_for_timeout(600)
        prof_text = page.inner_text("body")
        rec("Profile page shows registered user", email in prof_text or "Cloudflare E2E User" in prof_text, f"len={len(prof_text)}")

        # 8. Mobile responsiveness (no horizontal overflow)
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(f"{FRONTEND_URL}/catalog", wait_until="networkidle", timeout=30_000)
        page.wait_for_timeout(400)
        overflow = page.evaluate("() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 2")
        rec("Mobile 390x844 no horizontal overflow", not overflow, f"overflow={overflow}")

        browser.close()

    rec("Zero console errors", len(console_errors) == 0, f"errors={console_errors[:3]}")
    rec("Zero uncaught page errors", len(page_errors) == 0, f"errors={page_errors[:3]}")
    rec("Zero unexpected HTTP >=400 responses", len(failed_requests) == 0, f"failed={failed_requests[:3]}")

    print(f"\nE2E SUMMARY: {passed}/{total} checks passed.")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()

