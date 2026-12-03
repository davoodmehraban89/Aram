# ADR-014 — Ledger ↔ Pilot hierarchy mapping (OD-01, D-10)

- Status: Accepted (evidence-based, booklet section 17 — default refuted)
- Date: 2026-12-03

## Context

D-10: two namings for one hierarchy — ledger `T1..T4` vs Pilot
`general / subsidiary / detail1..4` — with no documented mapping. OD-01 defaults
to mapping ledger levels to Pilot levels in order and expects the reconstructed
full code to equal the `حساب` column for 100% of rows.

## Evidence (read-only probe of `data/source_ledgers/source_1404.xlsx`, 252,898 rows)

- `حساب` is **always a 4-digit** code (e.g. `8348`); stored as integer.
- `kol` is a **2-digit** general code (e.g. `14`); stored as integer.
- `T1_CODE..T4_CODE` are auxiliary identifiers (e.g. `117001`,
  `22200000000899`, `0`, `0`) — **concatenating T1..T4 equals `حساب` for 0 rows.**
- `AccountId == kol + حساب` for only **195,789 / 252,898 (~77%)**; it is
  unreliable (sometimes empty, sometimes a 14-digit code) and is **not used**.

The OD-01 default is therefore **refuted**: `حساب` is the subsidiary leaf, not a
concatenation of the T-codes.

## Decision (evidence wins, section 17 rule 3)

| Ledger column | Pilot level |
|---|---|
| `kol` | `general_code` |
| `حساب` | `subsidiary_code` |
| `T1_CODE` | `detail1_code` |
| `T2_CODE` | `detail2_code` |
| `T3_CODE` | `detail3_code` |
| `T4_CODE` | `detail4_code` |

- **Canonical account full code = `general_code + subsidiary_code`** (`kol + حساب`,
  6 digits). Auxiliary detail codes are preserved as text attributes but do not
  change the canonical account identity.
- All codes are text; leading zeros and length preserved (P-03). Integral numeric
  cells convert to text exactly (the canonical ledger stores codes as integers).
- Verifiable invariant: for 100% of rows `subsidiary_code == حساب` and
  `general_code == kol`; `canonical_full_code == general + subsidiary`.

## Rejected options

- T1..T4 → general..detail4 in order with concatenation == `حساب` (the OD-01
  default) — 0/252,898 rows; refuted.
- Using `AccountId` as the full code — only ~77% consistent; unreliable.

## Acceptance / proof

- Bidirectional conversion test (`ledger_to_pilot` / `pilot_to_ledger`) round-trips
  exactly (D-10).
- Real-data evidence test (read-only, skipped if data absent): subsidiary == `حساب`
  and general == `kol` for 100% of streamed rows.
