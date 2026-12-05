# Template packs (booklet 3 §3, B1-01; ADR-038)

A **pack** is versioned, company-specific data that drives the generic engine.
No company name, account code, or heading lives in source code — only here and
in the database (booklet 2 ب‌1). The automated generality test
(`backend/tests/test_pack_generality.py`) enforces this.

## Layout

```
packs/
  README.md            ← this file
  <pack-id>/
    pack.json          ← the validated pack (see schema below)
```

`packs/demo-co/` is a **synthetic** second company used only by tests to prove
the engine builds a different company with zero code changes (booklet 3 B1-01,
T1-04). It is not real financial data.

## `pack.json` schema (`aram.pack/v1`)

| Field | Type | Meaning |
|---|---|---|
| `pack_id` | str | unique pack identifier |
| `version` | str | pack version (semver) |
| `company_label` | str | display name (from pack, never source code) |
| `statements` | array | StatementTemplate objects |
| `notes` | array | NoteSpec objects |
| `internal_to_printed` | object | internal note id → printed note number (K-4) |

### StatementTemplate
- `statement`: `BS` | `IS` | `CF` | `EQ`
- `title`: display title
- `periods`: column keys (default `current`, `prior_restatement`, `prior_opening`)
- `rows[]`: `{order, label, note?: {internal, printed}, is_total?, sums?[]}`

### NoteSpec
- `printed`: printed note number
- `title`: display title
- `kind`: `K1`…`K9` (table kind, booklet 3 §3)
- `source`: `L` ledger · `D` derived · `M` manual · `B` budget · `X` text
- `lines[]`: display-line labels (the rounding unit, K-2)
- `statement?`: linking statement code
- `internal_ids[]`: internal note ids feeding this printed note

## Validation

`aram_backend.domain.pack.load_pack(path)` parses and validates a pack, raising
`PackError` on any structural defect (never silently coerced). Table kinds and
data sources are closed enums; every internal id referenced by a statement must
resolve through `internal_to_printed`.
