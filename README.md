# Aram

Audit-safe backend foundation for Aram financial statements (FastAPI + SQLAlchemy + Alembic) with a React/TypeScript review workbench. Built from official Iranian source ledgers and official statement workbooks; every persisted figure must trace back to source rows and pass the control set.

## Start here — AI agents

The [five-phase completion booklet](docs/booklet/ARAM_COMPLETION_FIVE_PHASES.fa.md)
is the active work order. Send **ادامه** to resume from remote evidence and
the last checkpoint.

**Read [`AGENTS.md`](AGENTS.md) first.** It is the entry point for every AI coding
agent working in this repository (Jules, Copilot, Codex, Arena, …). It carries the
source-of-truth rules, the work rules, and the pointer to the five-role agent
orchestration (ADR-033):

- Master prompt (read before starting or resuming any task):
  [`docs/agent-orchestration/MASTER_ORCHESTRATION_PROMPT.md`](docs/agent-orchestration/MASTER_ORCHESTRATION_PROMPT.md)
- Per-role prompts for separate sessions (A1/B1/F1/D1/T1):
  [`docs/agent-orchestration/AGENT_PROMPTS.md`](docs/agent-orchestration/AGENT_PROMPTS.md)
- Decision record: [`docs/adr/ADR-033-agent-orchestration.md`](docs/adr/ADR-033-agent-orchestration.md)

## Orientation — humans

| What | Where |
|---|---|
| Current state, phase table, open items | [`PROJECT_STATUS.md`](PROJECT_STATUS.md) |
| Append-only decision/event log | [`docs/PROJECT_LOG.md`](docs/PROJECT_LOG.md) |
| Architecture decision records | [`docs/adr/`](docs/adr/) |
| Acceptance policy | [`docs/ACCEPTANCE_POLICY.md`](docs/ACCEPTANCE_POLICY.md) |
| Authoritative work orders (booklets 1 & 2) | [`docs/booklet/`](docs/booklet/) |
| Latest handoff prompt | [`docs/handoff/LATEST_HANDOFF.md`](docs/handoff/LATEST_HANDOFF.md) |
| Backend (pilot workbench, API, controls) | [`backend/README.md`](backend/README.md) |
| Frontend (React + Vite + Vitest + Playwright) | [`frontend/`](frontend/) |
| Packaging | [`packaging/`](packaging/) |

## Quickstart

```bash
# Backend (Python 3.11+)
cd backend
python -m pip install -e ".[test]"
python -m pytest                      # full suite with coverage gates in CI

# Frontend (Node 22)
cd frontend
npm ci
npm run lint && npm run typecheck
npm run test:coverage && npm run build
```

## Governance quick notes

- `data/` and `samples/` are protected canonical data: read-only for agents; any
  change requires owner directive plus before/after tree-hash evidence.
- One dedicated branch and one focused PR per task; at most ~1,500 changed lines
  excluding tests/generated data (booklet 2, الف‌۵). The PR body must match
  `git diff --stat` and the real head exactly (الف‌۴).
- Merging and tagging are owner/reviewer actions only; a green CI on an unmerged
  PR is not acceptance evidence.
- The new-secret gate (`.secrets.baseline` + `scripts/check_secrets_baseline.py`)
  fails only on findings that are not in the reviewed baseline.
