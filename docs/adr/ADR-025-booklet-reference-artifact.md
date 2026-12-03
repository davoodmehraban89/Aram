# ADR-025 — Booklet reference artifact (source format + integrity anchor)

- Status: Accepted (B0)
- Date: 2026-12-03
- Booklet: §0 (this booklet is the product work order), §17 (default + proof + ADR,
  never query the owner), §19 (no committed binaries)

## Context

Mission item B0.1 asks for the booklet verbatim in `docs/booklet/BOOKLET_v1.0.md`
plus the SHA-256 of the original **docx** in a manifest. The actual source delivered
to the workspace is a **PDF**, not a docx:

- Original file: «کتابچهٔ اجرایی تکمیل Aram» (PDF, 14 pages).
- SHA-256: `7dd508274babd604f74d10b692464ce42f26a88c4a7116cfd861188abd4a2baf`
- Size: 745,088 bytes.

No `.docx` exists anywhere in the repository or the workspace. Committing the
original binary is prohibited by §19 (no binaries in Git).

A first-pass PDF text extraction was RTL-scrambled (Arabic presentation forms in
visual order). Committing that as "verbatim" would misrepresent the source.

## Decision (§17 default + proof)

1. **Anchor integrity on the original PDF's SHA-256**, recorded in
   `docs/booklet/MANIFEST.json`. The original binary is **not** committed (§19);
   the hash is the durable, verifiable reference. The manifest records that the
   real source is PDF and that B0.1's docx wording did not match the delivered
   artifact.
2. **Provide a readable, version-controlled derived text** in
   `docs/booklet/BOOKLET_v1.0.md`, extracted with `pymupdf` and re-ordered per line
   from visual RTL to logical reading order (whitespace-token reversal, NFC
   normalization). This is a **reading aid**, explicitly labelled as derived; minor
   hamza/punctuation artifacts may remain. The authoritative source is the original
   file identified by the hash above.
3. **No content is invented or "corrected"** (§19). The derived text is a faithful
   extraction, not a paraphrase or reconstruction.

## Proof

- `sha256sum` of the original PDF = the hash above (reproducible by any reviewer
  who has the original upload).
- `docs/booklet/MANIFEST.json` records format, size, page count, tool, and method.
- Page count 14 matches the original's `Page N of 14` footers.

## Consequences

- Reviewers verify the booklet against the original PDF by hash, not by trusting
  the derived Markdown byte-for-byte.
- If a docx original is later supplied, add its hash to the manifest as an
  additional anchor; do not silently replace the PDF anchor.
