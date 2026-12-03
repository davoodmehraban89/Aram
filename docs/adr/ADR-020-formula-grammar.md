# ADR-020 — Safe note formula grammar (Phase 3)

- Status: Accepted (Phase 3)
- Date: 2026-12-03
- Booklet: §15 Phase 3, P-05 (no eval of formulas), §7

## Context

Disclosure notes contain computed rows (subtotals, sums, derived figures). The
booklet forbids `eval`/`exec` of user formulas. We need a small, deterministic,
safe expression language that can reference account balances and other note rows.

## Decision

A restricted grammar parsed by a hand-written tokenizer + recursive-descent parser
into a whitelisted AST, evaluated with exact `Decimal`. **No `eval`, `exec`,
attribute access, imports, or arbitrary names.** Any unknown token/function fails
closed with `FormulaError`.

### Grammar (EBNF)

```
expr    := term (('+' | '-') term)*
term    := factor (('*' | '/') factor)*
factor  := NUMBER | STRING | '(' expr ')' | ('-' | '+') factor | call
call    := IDENT '(' [expr (',' expr)*] ')'
```

### Allowed functions

| Call | Meaning |
|---|---|
| `acct("code")` | closing balance of account (debit-positive, ADR-013) |
| `acct("code", "opening"\|"debit"\|"credit"\|"closing")` | selected field |
| `row(n)` | value of row `n` in the current note (must be earlier row) |
| `note("6", n)` | value of row `n` in note `6` |
| `sum(a, b, ...)` | exact sum |
| `abs(x)` | absolute value |

- Numbers are exact decimals; strings are double-quoted account/note codes.
- Division by zero raises `FormulaError` (never silently coerced).
- Evaluation order follows `row_order`; a row may only reference earlier rows in
  the same note. Cross-note references are resolved with cycle detection.

## Consequences

- Formulas are safe by construction (whitelist AST, no code execution).
- Values are reproducible: same balances + formula ⇒ same result.
- The note engine computes values on demand from the latest ledger import; the
  formula text is the single source of truth (no invented stored figures).

## Rejected alternatives

- Python `eval` with a restricted namespace: still executes arbitrary code and is
  explicitly forbidden (P-05).
- A full spreadsheet engine: unnecessary scope and a larger attack surface.
