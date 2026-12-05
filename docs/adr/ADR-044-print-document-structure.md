# ADR-044 — Print-document structure: numbering, cross-refs, TOC (B1-12)

- Status: accepted
- Date: 2026-12-05
- Scope: product domain (print-document structure). Implements the structural part
  of booklet 3 B1-12 (P6 foundation). Does not change ADR-033/034/035/037,
  protected data, or the ~1,500-line PR cap.

## Context

The acceptance requires a complete print document assembling the four statements,
notes 1–29, and narrative blocks with automatic numbering, cross-references, and a
table of contents, rendered offline (PDF/Word/Excel RTL, bundled Vazirmatn). The
structural mechanism — numbering, cross-reference resolution, TOC — is general and
independent of the renderer and of owner data.

## Decision

1. **`domain/print_document.py` is the structural mechanism.** `DocSection(key,
   kind, title, number?, refs)` with kinds statement/note/narrative.
   `build_print_document` assigns final numbers (an explicit pack/official number
   wins; otherwise auto-increment per kind), resolves every cross-reference to its
   target's number, and builds the TOC in document order.

2. **No dangling references, no duplicate numbers.** A cross-reference with no
   target raises `PrintDocumentError` (missing is not zero — §8 rule 13); a printed
   "see note X" pointing nowhere is a defect, never silently dropped. Duplicate
   keys and duplicate final numbers within a kind are structural errors. The same
   number across different kinds is allowed (statement 1 vs note 1).

3. **General + data-driven.** The section list, titles, and explicit numbers are
   pack data; no company constant in source. The renderer (offline RTL PDF/Word/
   Excel with bundled Vazirmatn) consumes the resolved `PrintDocument` in a later
   P6 phase; this PR delivers only the structure.

## Consequences

- The product gains a general, testable print-document structure; the renderer and
  the actual statement/note content assembly follow. No engine behavior change
  (pure domain). 17 tests cover numbering, cross-reference resolution, dangling-ref
  blocking, duplicate detection, and TOC order.
