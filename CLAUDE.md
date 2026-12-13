# Ebbflow

Open-source, self-hosted personal finance: bank connectors, categorization, overviews, forecasts.

- What is planned and where it stands: [docs/ROADMAP.md](docs/ROADMAP.md)
- Overall design: [docs/specs/2026-12-13-ebbflow-design.md](docs/specs/2026-12-13-ebbflow-design.md)
- Milestone specs go to `docs/specs/`, implementation plans to `docs/plans/`. Update the roadmap
  status when a milestone starts or ends.
- Local research and scratch notes go to `.claude/notes/` (git-ignored, never pushed).

## How to work: orchestrator and subagents

The main session is the **orchestrator**. It plans, splits work into tasks, delegates and reviews.
It does not write production code itself.

- **Implementation** (code, tests, migrations, config): spawn the `developer` subagent (Sonnet).
  One clearly scoped task per subagent, with the files, the expected behaviour and the tests it must
  add. Independent tasks run in parallel; tasks touching the same files run one after another.
- **Code lookups** ("where is X", "who calls Y"): spawn the `searcher` subagent (Haiku).
- **Advisor**: the advisor model is Opus (`advisorModel` in `.claude/settings.json`). The
  orchestrator and every subagent call the advisor before committing to an approach, when stuck,
  and before reporting a task as done.
- The orchestrator checks each subagent's result (diff, test output) before telling the user it is
  done. A subagent's report is not proof.

## Rules

- Build milestone by milestone. No features from later milestones "while we're at it".
- Every feature ships with automated tests. Connectors are tested against recorded or mocked bank
  responses; tests never contact a real bank.
- No credentials, IBANs or real transaction data in code, fixtures, logs or commits.
- Money is `Decimal` in Python and `NUMERIC(14,2)` in Postgres, never float.
- Frontend API types are generated from the backend's OpenAPI schema, not written by hand.
- Ebbflow only reads from banks. No payments, no write access.
