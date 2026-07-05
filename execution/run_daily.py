#!/usr/bin/env python3
"""Daily entry point wired to cron (08:00). Runs the whole pipeline:

    scrape UMM events  ->  build selection page  ->  open it in the browser

The human then ticks the relevant events and copies the WhatsApp message.

This is a thin orchestrator: it just chains the two deterministic tools and
opens the result. Keep real logic in scrape_umm_events.py / build_selection_page.py.

Env (see .env / .env.example):
    UMM_EVENTS_URL        events page (default https://w2.umm.de/?id=391)
    WHATSAPP_GROUP_LINK   https://chat.whatsapp.com/... (for the "open" button)
    TMP_DIR               intermediates dir (default .tmp)
    HEADLESS              "0" to watch the browser while scraping
    OPEN_BROWSER          "0" to skip auto-opening the page (e.g. on a server)
"""

from __future__ import annotations

import json
import os
import sys
import webbrowser
from pathlib import Path

# Load .env if python-dotenv is available (optional, best-effort).
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

import build_selection_page
import scrape_umm_events

TMP = Path(os.environ.get("TMP_DIR", ".tmp"))


def main() -> int:
    TMP.mkdir(parents=True, exist_ok=True)
    url = os.environ.get("UMM_EVENTS_URL", scrape_umm_events.DEFAULT_URL)
    headless = os.environ.get("HEADLESS", "1") != "0"

    print(f"[daily] scraping {url} …")
    try:
        html = scrape_umm_events.fetch_html(url, headless=headless)
    except Exception as e:  # noqa: BLE001 - surface any fetch failure clearly
        print(f"[daily] ERROR while fetching: {type(e).__name__}: {e}",
              file=sys.stderr)
        print("[daily] Is Playwright installed? -> pip install -r "
              "execution/requirements.txt && python -m playwright install chromium",
              file=sys.stderr)
        return 2

    (TMP / "umm_raw.html").write_text(html, encoding="utf-8")
    events = scrape_umm_events.parse_events(html)
    events = scrape_umm_events.annotate_new(events, TMP / "seen_events.json")
    (TMP / "events.json").write_text(
        json.dumps(events, ensure_ascii=False, indent=2))
    print(f"[daily] found {len(events)} event(s)")

    page = build_selection_page.build_html(
        events,
        os.environ.get("WHATSAPP_GROUP_LINK", ""),
        __import__("datetime").date.today().strftime("%d.%m.%Y"),
    )
    out = TMP / "auswahl.html"
    out.write_text(page, encoding="utf-8")
    print(f"[daily] selection page -> {out.resolve()}")

    if os.environ.get("OPEN_BROWSER", "1") != "0":
        webbrowser.open(out.resolve().as_uri())
        print("[daily] opened in browser — tick events, copy, paste to WhatsApp.")
    else:
        print(f"[daily] open manually: {out.resolve().as_uri()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
