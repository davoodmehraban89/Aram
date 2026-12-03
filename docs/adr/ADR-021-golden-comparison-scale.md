# ADR-021 — Golden comparison, display scale, and data-derived mapping (Phase 4)

- Status: Accepted (Phase 4, evidence-based per §17)
- Date: 2026-12-03
- Booklet: §15 Phase 4, D1 (rial-for-rial), OD-03 (scale), OD-08 (discrepancies)

## Context

V1 must reproduce `data/official_statements` rial-for-rial. The official sheets
display **million rial** (OD-03). The canonical ledger embeds the authoritative
mapping and statement figures, so no mapping is invented (§19).

## Evidence (read-only probe of `source_1404.xlsx`, year-1404 rows)

- Column 0 `یادداشت کل` is the **official note number** (`10`, `11`, `12-1`,
  `12-2`, `13`, `14`, `15`, `5`, `6`, …). Values `-` and `#N/A` mark unmapped rows.
- Column 25 `مانده صورت مالی` is the **statement balance in rial**, already
  reclassified and signed (e.g. receivables split into current `12-1` and
  non-current `12-2`). `CLOSING` is frequently NULL for these rows, so the
  statement figure is column 25, not the closing balance.
- Summing column 25 by column 0 and rounding to million rial (half-up, ADR-012)
  reproduces the official BS exactly:

| note | source Σ rial | ÷1e6 | official (million) | match |
|---|---|---|---|---|
| 10 | 673740636579631 | 673740636.58 | 673740637 | ✓ |
| 11 | 242193702502 | 242193.70 | 242194 | ✓ |
| 12-1 | 13386398349814 | 13386398.35 | 13386398 | ✓ |
| 12-2 | 8310167506886 | 8310167.51 | 8310168 | ✓ |
| 13 | 6839534905630 | 6839534.91 | 6839535 | ✓ |
| 14 | 11273649604593 | 11273649.60 | 11273650 | ✓ |
| 15 | 19951136477703 | 19951136.48 | 19951136 | ✓ |

## Decision

- **Data-derived mapping:** account → note number comes from column 0; the
  statement contribution is column 25. Nothing is invented.
- **Display scale 6, half-up** (ADR-012): `round_half_up(source_rial / 1e6, 0)`.
- `services/golden.compare_year` aggregates the source by note, reads the official
  sheets (`وضعيت مالي`=BS, `سودوزيان`=IS, `حقوق مالكانه`=EQ, `جريان هاي نقدي`=CF),
  and reports per-note match/delta.
- **OD-08:** every non-match is written to `docs/discrepancies.json` with source
  rial, rounded million, official million, and delta. Differences are surfaced,
  never silently corrected (P-01). BS matches exactly; IS/CF/EQ netting rules that
  are not derivable from the source are recorded as discrepancies for resolution.
- The generic engine also builds all four statement types (BS/IS/CF/EQ) from
  closing balances + sign policy for companies without pre-reclassified columns.

## Rejected alternatives

- Deriving the statement figure from `CLOSING`: NULL on most reclassified rows and
  ignores the current/non-current split — would not reproduce the official BS.
- Inventing IS netting rules to force a match: forbidden (§19); record as discrepancy.
