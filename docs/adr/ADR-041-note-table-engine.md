# ADR-041 — Note-table engine: L/D/M cell sources (B1-05)

- Status: accepted
- Date: 2026-12-05
- Scope: product domain (note tables). Implements booklet 3 B1-05 under
  ADR-038/039/040. Does not change ADR-033/034/035/037, protected data, or the
  ~1,500-line PR cap.

## Context

The golden denominator is dominated by note-table cells (5,329 of 5,357 for 1404).
Inspection of the official note sheets shows each table mixes:
- **ledger-derivable totals** (e.g. note 5 revenue = single account 618526 =
  243,097,686 million rial; note 7 SG&A total 62,814,143);
- **owner/analyst manual data** absent from every ledger — gas volumes (m³),
  revenue category splits (provincial/national/misc/export), overhead/project
  shares, and the cost-nature allocation (codes 2111/2117/… that map accounts to
  the 11 official nature lines).

Per §8 (rules 11/13) absent data is supplied only as documented manual input —
never estimated — and an undetermined cell blocks note approval.

## Decision

1. **Note tables are grids of typed cells.** `domain/note_table.NoteTableSpec`
   (kind K1–K9) holds `CellSpec(row, col, source, ref)`. Sources: `L` ledger
   (account total, display-rounded MR), `D` derived (a signed sum of other cells,
   parsed and evaluated safely — no `eval`, self-reference and cycles rejected),
   `M` documented manual input.

2. **No value is invented.** `build_note_table(spec, ledger_mr, manual)` reads L
   from ledger totals and M from documented inputs; an absent L/M ref yields
   `None` (undetermined), and a D cell with an undetermined operand is `None`.
   Undetermined cells block approval downstream (§8 rule 13). The layout and the
   account→cell mapping are pack data, never source code.

3. **Phasing / data boundary.** This PR delivers the engine mechanism + validation
   (the P2 foundation). Filling the detailed note-table cells requires the owner's
   documented manual inputs (volumes, splits, shares, nature allocations) and the
   pack table layouts; those are data dependencies, not code. The manual-input
   persistence + two-person approval workflow land with B1-09/F1-03 (P5). The
   ≥99.5% golden target is therefore gated on the owner supplying that data; the
   engine refuses to estimate it.

## Consequences

- The product gains a general, data-driven K1–K9 note-table engine; company
  specifics remain data. No engine behavior change to statements (pure domain).
- The honest completion boundary is recorded: detailed note tables await owner
  manual data; the agent builds the mechanism and refuses to fabricate inputs.
