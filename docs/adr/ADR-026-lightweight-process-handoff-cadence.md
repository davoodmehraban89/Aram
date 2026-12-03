# ADR-026 — Lightweight process & handoff cadence (AGENTS.md ↔ booklet §0.5)

- Status: Accepted (B0)
- Date: 2026-12-03
- Booklet: §0.5 (lightweight process), §0.1 (booklet is the product work order;
  AGENTS.md is process rules; report conflicts), §17 (default + proof + ADR)

## Context — the conflict (reported, not guessed)

Booklet §0.5 (verbatim, logical order):

> «سازی‌سبک فرایند (الزامی): سند تحلیلی جدید در ریشهٔ مخزن ساخته نشود. فایل‌های تحلیلی
> تاریخی ریشه (کاتالوگ‌ها و ماتریس‌ها) در یک PR جداگانه به docs/archive/ منتقل شوند. هر PR
> فقط PROJECT_STATUS.md و یک ورودی کوتاه docs/PROJECT_LOG.md را روزبه‌روز کند. هدف: کد و
> تست رشد کند، نه مستندات.»

`AGENTS.md` ("Project records") currently requires:

> "update `docs/handoff/LATEST_HANDOFF.md` after **every meaningful completed or
> rejected step** so a successor can resume without chat history"

These conflict: §0.5 mandates a lightweight per-PR record (status + a short log
entry only, "code and tests grow, not documentation"), while AGENTS.md mandates a
handoff rewrite after every step. The mission's owner decision resolves it
explicitly: **handoff is updated only at the end of each category (B0…B12), not
after every commit/step.**

## Decision (§17 default + owner decision embedded in the mission)

1. Amend `AGENTS.md` so the handoff cadence is **per category**, not per step:
   `docs/handoff/LATEST_HANDOFF.md` is refreshed at the **end of each B-category**
   (and on any governance change), not after every commit.
2. Keep the lightweight per-PR record required by §0.5: every PR updates
   `PROJECT_STATUS.md` and appends a **short** `docs/PROJECT_LOG.md` entry; add an
   ADR only when a decision is made. No new root-level analytical documents.
3. Historical root analytical docs are moved to `docs/archive/` (done in this B0
   PR via `git mv`, preserving history).
4. `MASTER_RECOVERY_PROMPT.md` and `CHATGPT_BOOTSTRAP_PROMPT.txt` stay stable unless
   the governance process itself changes (unchanged rule).

## Proof

- §0.5 text quoted above from `docs/booklet/BOOKLET_v1.0.md` (integrity anchored by
  ADR-025).
- The owner decision is stated in the mission's B0 item 4 ("handoff update only at
  end of each category, not every commit").
- This PR moves 14 root analytical docs to `docs/archive/` and adds no new root
  analytical document; root retains only `AGENTS.md` and `PROJECT_STATUS.md`.

## Consequences

- Successors resume from the per-category handoff plus `PROJECT_STATUS.md` and the
  short log, without a handoff rewrite on every commit.
- The conflict is resolved in the process file itself (AGENTS.md), so future agents
  read a consistent rule rather than re-discovering the conflict.
