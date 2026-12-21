# Milestone 4 – Plan

Spec: [2026-12-21-m4-categorization.md](../specs/2026-12-21-m4-categorization.md)

- [x] **1 Backend rules engine**: `ebbflow/categorize.py` (pure matching + `recategorize(session)`),
  `ebbflow/default_rules.py`, models, migration 0003, hooks in the sync sink and at startup.
- [x] **2 Backend API**: categories, category rules, transaction category, filters; OpenAPI export.
- [x] **3 Frontend**: category column, dialog and filter on Transactions, Categories page, texts,
  unit and e2e tests.
- [x] **4 Docs**: README, roadmap status.

Each task: tests first, then the checks CI runs.
