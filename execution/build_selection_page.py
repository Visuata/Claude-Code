#!/usr/bin/env python3
"""Build the self-contained event-selection page.

Layer 3 (execution) tool. Reads events JSON (from scrape_umm_events.py) and
writes a single standalone HTML file with:

  * one checkbox per event ("die Häkchen"),
  * a live-updating WhatsApp message built from the ticked events,
  * a "Kopieren" button (copies the message to the clipboard),
  * an "In WhatsApp öffnen" button (opens the group via WHATSAPP_GROUP_LINK),

so the user ticks the relevant events, copies the ready message and pastes it
into the WhatsApp group. No network needed to render — everything is inlined.

Usage:
    python build_selection_page.py [--in .tmp/events.json]
                                   [--out .tmp/auswahl.html]
                                   [--group-link https://chat.whatsapp.com/XXXX]
"""

from __future__ import annotations

import argparse
import html
import json
import os
from datetime import date
from pathlib import Path

TMP = Path(os.environ.get("TMP_DIR", ".tmp"))
DEFAULT_IN = TMP / "events.json"
DEFAULT_OUT = TMP / "auswahl.html"


def _esc(s: str) -> str:
    return html.escape(s or "", quote=True)


def build_html(events: list[dict], group_link: str, header_date: str) -> str:
    # Event payload for the page's JS (message building happens client-side so
    # the text updates live as boxes are ticked).
    events_json = json.dumps(events, ensure_ascii=False)
    group_link_esc = _esc(group_link)

    rows = []
    for i, ev in enumerate(events):
        meta = " · ".join(
            p for p in (_esc(ev.get("date", "")),
                        _esc(ev.get("time", "")),
                        _esc(ev.get("location", ""))) if p
        )
        new_badge = '<span class="badge">neu</span>' if ev.get("is_new") else ""
        link = ev.get("url", "")
        title_html = _esc(ev.get("title", "(ohne Titel)"))
        if link:
            title_html = f'<a href="{_esc(link)}" target="_blank" rel="noopener">{title_html}</a>'
        rows.append(f"""
        <label class="event">
          <input type="checkbox" data-idx="{i}" onchange="render()">
          <span class="ev-body">
            <span class="ev-title">{title_html} {new_badge}</span>
            <span class="ev-meta">{meta}</span>
          </span>
        </label>""")

    rows_html = "\n".join(rows) if rows else (
        '<p class="empty">Heute wurden keine Veranstaltungen gefunden.</p>'
    )

    return f"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>UMM-Veranstaltungen · Auswahl</title>
<style>
  :root {{ color-scheme: light dark; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
         margin: 0; padding: 1.5rem; line-height: 1.45;
         background: #f5f6f8; color: #1a1a1a; }}
  @media (prefers-color-scheme: dark) {{
    body {{ background: #14161a; color: #e8e8e8; }}
    .card, .msg {{ background: #1e2127 !important; border-color: #333 !important; }}
    textarea {{ background: #14161a; color: #e8e8e8; border-color: #333; }}
  }}
  .wrap {{ max-width: 760px; margin: 0 auto; }}
  h1 {{ font-size: 1.35rem; margin: 0 0 .25rem; }}
  .sub {{ color: #6b7280; font-size: .9rem; margin: 0 0 1.25rem; }}
  .card {{ background: #fff; border: 1px solid #e3e6ea; border-radius: 12px;
          padding: .5rem .75rem; margin-bottom: 1.25rem; }}
  .event {{ display: flex; gap: .75rem; align-items: flex-start;
           padding: .7rem .4rem; border-bottom: 1px solid #eef0f3; cursor: pointer; }}
  .event:last-child {{ border-bottom: none; }}
  .event input {{ margin-top: .2rem; width: 1.15rem; height: 1.15rem; flex: none; }}
  .ev-title {{ display: block; font-weight: 600; }}
  .ev-title a {{ color: inherit; }}
  .ev-meta {{ display: block; color: #6b7280; font-size: .88rem; margin-top: .1rem; }}
  .badge {{ background: #10b981; color: #fff; font-size: .68rem; font-weight: 700;
           padding: .05rem .4rem; border-radius: 999px; vertical-align: middle; }}
  .toolbar {{ display: flex; gap: .5rem; flex-wrap: wrap; margin: 0 0 .75rem; }}
  button {{ font: inherit; font-weight: 600; border: none; border-radius: 9px;
           padding: .6rem 1rem; cursor: pointer; }}
  .primary {{ background: #25d366; color: #063; }}
  .ghost {{ background: #e5e7eb; color: #111; }}
  @media (prefers-color-scheme: dark) {{ .ghost {{ background: #2a2f37; color: #eee; }} }}
  .count {{ font-size: .85rem; color: #6b7280; align-self: center; margin-left: auto; }}
  .msg h2 {{ font-size: .95rem; margin: 0 0 .5rem; }}
  textarea {{ width: 100%; min-height: 150px; border: 1px solid #e3e6ea;
             border-radius: 10px; padding: .75rem; font-family: ui-monospace,
             SFMono-Regular, Menlo, monospace; font-size: .9rem; resize: vertical; }}
  .hint {{ font-size: .82rem; color: #6b7280; margin-top: .5rem; }}
  .empty {{ padding: 1rem; color: #6b7280; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>Veranstaltungen der Uniklinik Mannheim</h1>
  <p class="sub">Abgefragt am {_esc(header_date)}. Hake die relevanten an —
     die WhatsApp-Nachricht baut sich unten automatisch auf.</p>

  <div class="card" id="list">
    {rows_html}
  </div>

  <div class="toolbar">
    <button class="ghost" type="button" onclick="setAll(true)">Alle</button>
    <button class="ghost" type="button" onclick="setAll(false)">Keine</button>
    <span class="count" id="count">0 ausgewählt</span>
  </div>

  <div class="card msg">
    <h2>WhatsApp-Nachricht</h2>
    <textarea id="out" readonly placeholder="Noch nichts ausgewählt…"></textarea>
    <div class="toolbar" style="margin-top:.75rem">
      <button class="primary" type="button" onclick="copyMsg()">📋 Kopieren</button>
      <button class="ghost" type="button" onclick="openGroup()">In WhatsApp öffnen</button>
    </div>
    <p class="hint">Kopieren → „In WhatsApp öffnen" → in die Gruppe einfügen
       und senden. (WhatsApp erlaubt kein automatisches Vorbefüllen von
       Gruppentext, deshalb der Einfügen-Schritt.)</p>
  </div>
</div>

<script>
const EVENTS = {events_json};
const GROUP_LINK = "{group_link_esc}";

function selected() {{
  return [...document.querySelectorAll('input[type=checkbox]:checked')]
    .map(cb => EVENTS[+cb.dataset.idx]);
}}

function buildMessage(evs) {{
  if (!evs.length) return "";
  const lines = ["*Veranstaltungen – Uniklinik Mannheim*", ""];
  for (const e of evs) {{
    let l = "📅 *" + (e.title || "Veranstaltung") + "*";
    const meta = [e.date, e.time, e.location].filter(Boolean).join(" · ");
    if (meta) l += "\\n" + meta;
    if (e.url) l += "\\n" + e.url;
    lines.push(l, "");
  }}
  return lines.join("\\n").trim();
}}

function render() {{
  const evs = selected();
  document.getElementById('out').value = buildMessage(evs);
  document.getElementById('count').textContent =
    evs.length + (evs.length === 1 ? " ausgewählt" : " ausgewählt");
}}

function setAll(v) {{
  document.querySelectorAll('input[type=checkbox]').forEach(cb => cb.checked = v);
  render();
}}

async function copyMsg() {{
  const txt = document.getElementById('out').value;
  if (!txt) {{ alert("Bitte zuerst Veranstaltungen auswählen."); return; }}
  try {{ await navigator.clipboard.writeText(txt); }}
  catch (e) {{
    const ta = document.getElementById('out');
    ta.removeAttribute('readonly'); ta.select();
    document.execCommand('copy'); ta.setAttribute('readonly', '');
  }}
  const b = event.target; const old = b.textContent;
  b.textContent = "✓ Kopiert"; setTimeout(() => b.textContent = old, 1500);
}}

function openGroup() {{
  if (!GROUP_LINK) {{
    alert("Kein WhatsApp-Gruppenlink gesetzt (WHATSAPP_GROUP_LINK in .env).");
    return;
  }}
  window.open(GROUP_LINK, "_blank");
}}

render();
</script>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the event selection page.")
    ap.add_argument("--in", dest="inp", default=str(DEFAULT_IN))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--group-link",
                    default=os.environ.get("WHATSAPP_GROUP_LINK", ""))
    args = ap.parse_args(argv)

    events = json.loads(Path(args.inp).read_text(encoding="utf-8"))
    page = build_html(events, args.group_link, date.today().strftime("%d.%m.%Y"))

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(f"[build] selection page -> {out}  ({len(events)} events)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
