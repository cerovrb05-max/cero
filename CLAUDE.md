# CERO: rules for every session

Build brief: `docs/build_prompt.md`. Synopsis: `docs/report.pdf` (kept out of git, because it has student details and the repo is public).

## Honesty rules
1. Never invent data, numbers, citations, labels or results. Mocks only in `tests/`. Without real models the app says "No model configured".
2. Local energy (CodeCarbon) and API energy (EcoLogits, always "estimated") stay in separate columns. CPU energy is "measured" only from hardware counters. RAM is an estimate.
3. Report failures and results where CERO loses, plainly.
4. Never tune on test data. `freeze` and commit before the first test run. The code enforces this; do not work around it.
5. Check installed source or current docs for CodeCarbon, EcoLogits and provider APIs. Versions are pinned.
6. A missing value stays missing (None, "not available"). Never replace it with 0.

## Key decisions
- The team chooses the models. Three slots plus an optional judge in `config/models.yaml`; keys only in `.env`.
- Spend no money without asking. Paid slots are blocked by `budget.allow_paid_calls`.
- Never swap a model silently. Artifacts carry a fingerprint of the models and are ignored if a slot changes.
- Evaluation = the same `Pipeline` as the website with a cache-only gateway.
- Energy measured on another computer must not be shown as this one's (`local_energy.machine`).
- Do not deploy publicly.

## Commands
`python -m cero --help` lists everything. Tests: `python -m pytest -q`. Website: `python -m cero serve`.

After each step: run the tests, commit, add an entry to `PROGRESS.md`.
