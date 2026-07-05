# Execution (Layer 3 — Doing the work)

Deterministic Python scripts. These are the reliable, testable tools that do
the actual work: API calls, data processing, file operations, DB interactions.

## Rules

- **Deterministic & testable.** Same inputs → same outputs. No hidden state.
- **Config from `.env`.** Load secrets/tokens via environment variables, never
  hard-code them. See `.env.example`.
- **Well commented.** Explain intent, inputs, outputs, and edge cases.
- **Reusable.** Before writing a new script, check whether one already exists.
- **Fail loudly.** Clear errors and non-zero exit codes so Layer 2 can react.

## Conventions

- One script per capability: `scrape_single_site.py`, `export_to_sheet.py`.
- Intermediates go in `.tmp/` (gitignored, always regenerable).
- Deliverables go to cloud services (Google Sheets/Slides/Drive).

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in real values
```
