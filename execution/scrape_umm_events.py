#!/usr/bin/env python3
"""Scrape public events ("Veranstaltungen für die Öffentlichkeit") from the
Universitätsklinikum Mannheim (UMM) events page.

Layer 3 (execution) tool. Deterministic, testable, no interactive parts.

Two modes:
  --url  <URL>   Fetch the live page with a real browser (Playwright/Chromium),
                 needed because umm.de blocks simple HTTP clients (403). Saves
                 the raw HTML to .tmp/umm_raw.html for later calibration.
  --html <FILE>  Parse a previously saved HTML file (offline). Use this to
                 develop/calibrate the selectors without hitting the network.

Output: a JSON array of events written to --out (default .tmp/events.json) and
echoed to stdout. Each event:
    {
      "title":   str,
      "date":    str,   # raw as found, e.g. "12. März 2026"
      "time":    str,   # e.g. "18:00 Uhr" or ""
      "location":str,
      "url":     str,   # detail link if any
      "id":      str,   # stable hash for dedup/"is new?" tracking
      "is_new":  bool   # not seen in a previous run (see --seen-store)
    }

CALIBRATION NOTE: the UMM page could not be inspected from the build
environment (no egress + bot protection), so parse_events() uses a *generic
heuristic*: it locates German date strings and lifts the surrounding block.
On the first real run, dump .tmp/umm_raw.html, look at the actual markup, and
tighten the selectors in parse_events(). Then update the directive.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

# --- Config / paths -------------------------------------------------------

DEFAULT_URL = os.environ.get("UMM_EVENTS_URL", "https://w2.umm.de/?id=391")
TMP = Path(os.environ.get("TMP_DIR", ".tmp"))
RAW_HTML_PATH = TMP / "umm_raw.html"
DEFAULT_OUT = TMP / "events.json"
DEFAULT_SEEN = TMP / "seen_events.json"

# A realistic desktop Chrome UA — umm.de rejects obvious bots.
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

# German date patterns, e.g. "12. März 2026" or "12.03.2026" or "12.03.26".
MONTHS = (
    "Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|"
    "November|Dezember"
)
RE_DATE_LONG = re.compile(rf"\b(\d{{1,2}})\.\s*({MONTHS})\s*(\d{{4}})\b")
RE_DATE_NUM = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{2,4})\b")
# Time: colon form (18:00, optionally " Uhr") OR dot form only when "Uhr"
# follows (18.00 Uhr). Dot form without "Uhr" is skipped so a date like
# "05.04" is never misread as a time.
RE_TIME = re.compile(r"\b(\d{1,2}):(\d{2})\b(?:\s*Uhr)?|\b(\d{1,2})\.(\d{2})\s*Uhr\b")


def _extract_time(text: str) -> str:
    m = RE_TIME.search(text)
    if not m:
        return ""
    h, mi = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
    return f"{int(h):02d}:{mi} Uhr"


# --- Fetching (live mode, needs network + browser) ------------------------

def fetch_html(url: str, headless: bool = True, timeout_ms: int = 45000) -> str:
    """Load `url` in a real Chromium via Playwright and return the HTML.

    Kept separate from parsing so the parser can be unit-tested offline.
    Requires: pip install playwright  (browser at PLAYWRIGHT_BROWSERS_PATH).
    """
    from playwright.sync_api import sync_playwright  # imported lazily

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        try:
            ctx = browser.new_context(
                user_agent=USER_AGENT,
                locale="de-DE",
                extra_http_headers={"Accept-Language": "de-DE,de;q=0.9"},
            )
            page = ctx.new_page()
            page.goto(url, wait_until="networkidle", timeout=timeout_ms)
            # Give any lazy content a moment; harmless if already loaded.
            page.wait_for_timeout(1500)
            return page.content()
        finally:
            browser.close()


# --- Parsing (offline-testable) -------------------------------------------

def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _make_id(title: str, date: str) -> str:
    key = f"{_clean(title).lower()}|{_clean(date).lower()}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


LOC_KEYWORDS = ("Hörsaal", "Haus", "Raum", "Gebäude", "Klinikum", "Klinik",
                "Zentrum", "Saal", "Campus", "Aula", "Foyer", "online")


def _find_location(el, date: str) -> str:
    """Pick the shortest leaf-ish child element mentioning a venue keyword,
    then strip any date/time that bled in. Returns "" if none found."""
    best = ""
    for child in el.find_all(["p", "span", "div", "td", "address", "li"]):
        t = _clean(child.get_text(" "))
        if not t or len(t) > 120:
            continue
        low = t.lower()
        if not any(kw.lower() in low for kw in LOC_KEYWORDS):
            continue
        cleaned = _clean(RE_TIME.sub(" ", t.replace(date, " "))).strip(" ,·-")
        if cleaned and (not best or len(cleaned) < len(best)):
            best = cleaned
    return best


def parse_events(html: str) -> list[dict]:
    """Best-guess extraction of events from the page HTML.

    Heuristic (calibrate against real markup, see module docstring):
      1. Parse the DOM.
      2. Find text nodes containing a German date.
      3. From each date's nearest sensible container, pull title / time /
         location / detail link.

    Returns a de-duplicated list preserving document order.
    """
    from bs4 import BeautifulSoup  # imported lazily

    soup = BeautifulSoup(html, "html.parser")

    # Drop noise so heuristics don't latch onto nav/footer dates.
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()

    events: list[dict] = []
    seen_ids: set[str] = set()

    # Candidate containers: prefer elements that look like list/article items,
    # fall back to any block element whose text holds a date.
    candidates = soup.find_all(
        ["article", "li", "tr", "div", "section"], recursive=True
    )

    for el in candidates:
        text = _clean(el.get_text(" "))
        if not text or len(text) > 600:
            # Too long => almost certainly a wrapper, not a single event.
            continue

        m = RE_DATE_LONG.search(text) or RE_DATE_NUM.search(text)
        if not m:
            continue

        # Skip if a *child* also matches the same date (keep the tightest block).
        child_match = any(
            (RE_DATE_LONG.search(_clean(c.get_text(" ")))
             or RE_DATE_NUM.search(_clean(c.get_text(" "))))
            for c in el.find_all(["article", "li", "tr", "div", "section"])
            if _clean(c.get_text(" "))
        )
        if child_match:
            continue

        date = _clean(m.group(0))

        # Title: nearest heading, else the anchor text, else first line.
        title = ""
        heading = el.find(["h1", "h2", "h3", "h4", "h5", "strong", "b"])
        if heading:
            title = _clean(heading.get_text(" "))
        link = el.find("a", href=True)
        if not title and link:
            title = _clean(link.get_text(" "))
        if not title:
            # First chunk of text before the date as a last resort.
            title = _clean(text.split(date)[0]) or _clean(text)[:80]

        time = _extract_time(text)
        location = _find_location(el, date)

        href = link["href"] if link else ""
        if href and href.startswith("/"):
            href = "https://w2.umm.de" + href

        ev_id = _make_id(title, date)
        if ev_id in seen_ids:
            continue
        seen_ids.add(ev_id)

        events.append({
            "title": title,
            "date": date,
            "time": time,
            "location": location,
            "url": href,
            "id": ev_id,
        })

    return events


# --- "Is new?" tracking ---------------------------------------------------

def annotate_new(events: list[dict], seen_store: Path) -> list[dict]:
    """Mark events not present in a previous run as is_new, then persist ids."""
    seen: set[str] = set()
    if seen_store.exists():
        try:
            seen = set(json.loads(seen_store.read_text()))
        except (ValueError, OSError):
            seen = set()
    for ev in events:
        ev["is_new"] = ev["id"] not in seen
    seen |= {ev["id"] for ev in events}
    seen_store.parent.mkdir(parents=True, exist_ok=True)
    seen_store.write_text(json.dumps(sorted(seen)))
    return events


# --- CLI ------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Scrape UMM public events.")
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--url", help=f"Live page URL (default {DEFAULT_URL})")
    src.add_argument("--html", help="Parse a saved HTML file instead of fetching")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="Output JSON path")
    ap.add_argument("--seen-store", default=str(DEFAULT_SEEN),
                    help="File tracking previously seen event ids")
    ap.add_argument("--no-headless", action="store_true",
                    help="Show the browser window (debugging)")
    args = ap.parse_args(argv)

    if args.html:
        html = Path(args.html).read_text(encoding="utf-8", errors="replace")
    else:
        url = args.url or DEFAULT_URL
        html = fetch_html(url, headless=not args.no_headless)
        RAW_HTML_PATH.parent.mkdir(parents=True, exist_ok=True)
        RAW_HTML_PATH.write_text(html, encoding="utf-8")
        print(f"[scrape] raw HTML saved to {RAW_HTML_PATH}", file=sys.stderr)

    events = parse_events(html)
    events = annotate_new(events, Path(args.seen_store))

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(events, ensure_ascii=False, indent=2))
    print(f"[scrape] {len(events)} event(s) -> {out}", file=sys.stderr)
    print(json.dumps(events, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
