# ADR-028 — Remove the Pyodide / Pages / CDN browser edition (الف‌1)

- Status: Accepted (C0)
- Date: 2026-12-03
- Booklet: booklet 2 الف‌1, §16 (no runtime network); booklet 1 §19 (no committed binaries)

## Context

PR #96 carried a browser edition of the pilot: a Pyodide/WebAssembly UI served via
GitHub Pages and commit-pinned CDN URLs. For an offline financial tool this is a
runtime-network dependency (booklet 2 الف‌1 / §16) and it placed built output inside
`docs/`, colliding with governance documents. It also committed binary wheels
(`openpyxl`, `et_xmlfile`) under `webapp/vendor/` and `docs/vendor/` (§19).

Files removed in this PR:

- `webapp/` (UI shell + `vendor/` wheels)
- `docs/app.js`, `docs/index.html`, `docs/bridge.py`, `docs/styles.css`
- `docs/py/` (Pyodide copy of the engine), `docs/vendor/` (wheels)
- `scripts/build_webapp.py`
- `.github/workflows/pilot-pages.yml`

Governance content in `docs/` is kept (`ACCEPTANCE_POLICY.md`, `DECISION_LOG.md`,
`PROJECT_LOG.md`, `adr/`, `archive/`, `booklet/`, `handoff/`, `reviews/`,
`discrepancies.json`, etc.).

## Decision (§14 default + proof)

1. **Remove** the browser edition from the accepted path (this PR). Verified safe: no
   `backend/src` or `frontend/src` code references `webapp/`, `docs/py`, `docs/vendor`,
   `build_webapp`, or `pilot-pages`; the only references were inside the removed files
   themselves. Backend/Frontend CI are path-filtered to `backend/**` / `frontend/**`,
   so removal does not affect them.
2. **Preserve the work in Git history.** Booklet 2 الف‌1 asks to keep the browser edition
   on a separate unmergeable branch `experiment/browser-edition`. This Arena session is
   constrained to a **single branch** (`arena/094f314c-aram`) and must not create, switch
   to, or push any other branch. Creating `experiment/browser-edition` is therefore an
   **owner / non-Arena action**. The intent (do not lose the work) is satisfied because the
   full browser edition remains recoverable from Git history at head `46253c9` and the
   earlier pilot commits; `git rm` here removes it from the working tree only, not history.
   Recommended owner command (outside Arena):
   `git branch experiment/browser-edition 46253c94405abd065dfc5e8cf080b295cb83cde4 && git push origin experiment/browser-edition`.
   **Owner explicitly requested this command on 2026-12-03 review.** The Arena
   single-branch session constraint still blocks the agent from creating/pushing any
   branch other than `arena/094f314c-aram` (system-level, not overridable by task
   instructions), so the agent reports the block and continues independent work
   (booklet 2 §14). Preservation is already guaranteed without the named branch: tag
   **`v1.0.0` points to `46253c9`**, whose tree contains the full browser edition, so
   `git show v1.0.0:webapp/app.js` (etc.) recovers every removed file permanently, even
   after #97 merges. The owner can create the named branch via the one-liner above or
   GitHub UI (Branches → New branch → source `46253c9`).
3. The backend in-memory pilot subsystem (`pilot_engine.py`, `pilot_store.py`,
   `pilot_api.py`, `pilot_editing.py`, `static/pilot`) is **not** removed here. It is legacy
   (الف‌2): the persistent core is the main product path. It is secured in **C8** (B1) and
   retired/relocated per the target layout afterwards; `pilot_engine.py` is retained as a
   logic reference until its exception-queue logic is persisted in `domain/` (C4/B4).

## Proof

- `grep -rnE "webapp|docs/py|docs/vendor|build_webapp|pilot-pages" backend/src frontend/src`
  → no code references (only the removed `build_webapp.py` / `pilot-pages.yml` self-refs).
- `main.py` mounts `statement_router` + `admin_router` (persistent) alongside the legacy
  `pilot_router`; `domain/controls.py` + `domain/money.py` run on stored `LedgerBalance`.
- Removed wheels are binary artifacts (§19); their removal reduces committed binaries.

## Consequences

- The accepted path is offline-only (no Pages/CDN/Pyodide). The single reference UI is the
  React workbench (`frontend/`), developed further in C7.
- The browser edition is recoverable from history; the named experiment branch is an owner
  action recorded here, not performed in this single-branch session.
