# Directives (Layer 1 — What to do)

SOPs written in Markdown. Each file describes a repeatable task in natural
language, the way you'd brief a mid-level employee.

## Every directive should define

- **Goal** — what outcome this produces
- **Inputs** — what data/parameters are required
- **Tools/scripts** — which `execution/` scripts to run, in what order
- **Outputs** — where the result lands (deliverable vs intermediate)
- **Edge cases** — known failure modes, API limits, timing, retries

## Conventions

- One directive per task, named after the task: `scrape_website.md`,
  `build_dossier.md`, etc.
- Directives are **living documents**. Update them when you learn something
  (API constraints, better approaches, common errors).
- Don't create or overwrite a directive without asking, unless told to.

## Template

```markdown
# <Task Name>

## Goal
<one-line outcome>

## Inputs
- <input>: <description>

## Steps
1. Run `execution/<script>.py` with <inputs> → produces <output>
2. ...

## Outputs
- <deliverable or intermediate path>

## Edge cases & learnings
- <API limit / timing / known error and how to handle it>
```
