# UMM-Veranstaltungen → WhatsApp

## Goal

Jeden Tag um 08:00 die öffentlichen Veranstaltungen des Universitätsklinikums
Mannheim abfragen, dem Nutzer zur Auswahl anzeigen (Checkboxen) und aus den
angehakten Veranstaltungen eine fertige WhatsApp-Nachricht erzeugen, die er in
seine WhatsApp-Gruppe einfügt.

## Warum halbautomatisch?

- WhatsApp bietet **keine** offizielle Möglichkeit, automatisiert in eine Gruppe
  zu senden (die Business-Cloud-API kann grundsätzlich nicht in Gruppen posten).
- Der Nutzer will die Veranstaltungen ohnehin täglich selbst auswählen.
- Deshalb: System bereitet alles vor → letzter Schritt ist Einfügen + Senden per
  Hand (ein Klick). ToS-konform, keine fragile Bridge.

## Wichtige Randbedingungen (gelernt beim Aufsetzen)

- **umm.de blockt einfache HTTP-Clients (403).** Es braucht einen *echten*
  Browser → `scrape_umm_events.py` nutzt Playwright/Chromium mit realem
  User-Agent. Ein `requests`/`urllib`-Abruf funktioniert NICHT.
- **Läuft auf dem Rechner des Nutzers**, nicht in der Cloud-/CI-Umgebung (die hat
  keinen Internetzugang und keinen Browser mit Netzzugriff).
- **Selektoren sind an das echte Markup kalibriert** (Stand: getestet gegen
  eine reale Seiten-Kopie mit 10 Veranstaltungen). Eine generische Datums-
  Heuristik bleibt als Fallback, falls sich das Markup ändert.

## Inputs

- `UMM_EVENTS_URL` (Default `https://w2.umm.de/?id=391`)
- `WHATSAPP_GROUP_LINK` – Einladungslink der Gruppe (für den „In WhatsApp öffnen"-
  Button). In `.env` setzen.
- Optional: `HEADLESS=0` (Browser sichtbar), `OPEN_BROWSER=0` (Seite nicht
  automatisch öffnen, z. B. auf einem Server).

## Steps

1. `python execution/run_daily.py` — Orchestrator, tut alles unten in einem:
   1. `scrape_umm_events.fetch_html()` lädt die Seite mit echtem Browser,
      speichert Roh-HTML nach `.tmp/umm_raw.html`.
   2. `scrape_umm_events.parse_events()` extrahiert Titel/Datum/Zeit/Ort/Link →
      `.tmp/events.json`. Neue (bisher ungesehene) Events werden mit `is_new`
      markiert (Store: `.tmp/seen_events.json`).
   3. `build_selection_page.build_html()` erzeugt `.tmp/auswahl.html` (Checkboxen
      + Live-WhatsApp-Nachricht + „Kopieren"-Button).
   4. Öffnet die Seite im Browser.
2. Nutzer hakt relevante Veranstaltungen an → „Kopieren" → „In WhatsApp öffnen" →
   in die Gruppe einfügen → senden.

Einzelaufruf der Tools (Debug/Test):
```bash
# offline aus gespeichertem HTML parsen (kein Netz nötig)
python execution/scrape_umm_events.py --html .tmp/umm_raw.html
# Seite aus vorhandener events.json neu bauen
python execution/build_selection_page.py --group-link "$WHATSAPP_GROUP_LINK"
```

## Setup (einmalig, auf dem Rechner des Nutzers)

```bash
pip install -r execution/requirements.txt
python -m playwright install chromium
cp .env.example .env          # WHATSAPP_GROUP_LINK eintragen
python execution/run_daily.py # Testlauf
```

Täglich um 08:00 per cron (Linux/macOS), `crontab -e`:
```
0 8 * * *  cd /PFAD/zu/Claude-Code && /usr/bin/python3 execution/run_daily.py >> .tmp/daily.log 2>&1
```
Der Rechner muss um 08:00 laufen. Für einen Dauerläufer (Server/Raspberry Pi)
ohne Bildschirm `OPEN_BROWSER=0` setzen und stattdessen den Pfad aus dem Log
öffnen, oder eine Benachrichtigung anhängen.

## Outputs

- Intermediate: `.tmp/events.json`, `.tmp/umm_raw.html`, `.tmp/auswahl.html`
- Deliverable: die in die WhatsApp-Gruppe eingefügte Nachricht (durch den Nutzer)

## Selektoren (kalibriert) & Self-Annealing

Die echte Struktur pro Veranstaltung (`_parse_events_structured`):

| Feld  | Selektor |
|-------|----------|
| Item  | `.events-vertical-big__item` |
| Datum | `.eventstartdate` → `.eventday` `.eventmonth` `.eventyear` |
| Zeit  | `.eventstarttime` / `.eventendtime` → `.eventhour` `.eventminute` |
| Titel | `h2.eventtitle > a` (Text + href) |
| Ort   | `.eventlocation` → `.locationname` (Präfix „Ort:" wird entfernt) |
| Link  | relativ → `https://www.umm.de` davor |

Falls umm.de das Layout ändert und plötzlich 0 Events kommen (obwohl welche
sichtbar sind), greift der generische `_parse_events_heuristic`-Fallback. Dann:

1. `.tmp/umm_raw.html` öffnen, neue Struktur ansehen.
2. Selektoren in `_parse_events_structured` anpassen.
3. `python execution/scrape_umm_events.py --html .tmp/umm_raw.html` gegentesten.
4. Diese Tabelle + das Directive aktualisieren.

## Edge cases & Learnings

- **Keine Veranstaltungen:** `events.json` ist `[]`; die Seite zeigt „Heute
  wurden keine Veranstaltungen gefunden." → nichts senden.
- **Datum vs. Uhrzeit:** „05.04.2026" darf nicht als „05:04 Uhr" gelesen werden.
  `RE_TIME` akzeptiert Punkt-Uhrzeiten nur mit nachfolgendem „Uhr". (Getestet.)
- **Doppelte Events:** über `id` (Hash aus Titel+Datum) dedupliziert.
- **umm.de-Layoutänderung:** wenn plötzlich 0 Events trotz sichtbarer Termine →
  Selektoren neu kalibrieren (siehe oben).
- **WhatsApp-Gruppentext:** kann nicht automatisch vorbefüllt werden; der
  Einfüge-Schritt bleibt manuell (bewusste Design-Entscheidung).
