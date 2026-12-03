"""Single-source Persian normalization and exact cell decoding (P-03, P-04).

Every Persian text input passes through :func:`normalize_fa` (booklet P-04).
Account/note codes are always text and keep leading zeros and length (P-03);
they are never numerified. Excel floats become :class:`~decimal.Decimal` through
the shortest round-trip ``repr`` so no binary float artifact survives (D-04).

Evidence (read-only probe of data/source_ledgers/source_1404.xlsx, 252898 rows):
the canonical ``حساب`` and ``kol`` cells are stored as integers and there are no
fractional rial cells. The booklet D-04 default "raw numeric code -> explicit
error" is therefore refuted by the real data (section 17 rule 3, evidence wins):
integral numeric codes are accepted and converted to text exactly, text codes
keep their leading zeros, and only non-integral/ambiguous numeric codes raise.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

# Arabic -> Persian letters and Persian/Arabic-Indic digits -> Latin (P-04, §8).
_TRANSLATION = {
    0x064A: 0x06CC,  # Arabic yeh  ي -> Persian yeh ی
    0x0643: 0x06A9,  # Arabic kaf  ك -> Persian kaf ک
    0x0640: None,    # tatweel / kashida ـ  removed
    0x00A0: None,    # no-break space removed
    0x200B: None,    # zero-width space removed
    0x200E: None,    # left-to-right mark removed
    0x200F: None,    # right-to-left mark removed
    0xFEFF: None,    # zero-width no-break space / BOM removed
}
for _i in range(10):
    _TRANSLATION[0x06F0 + _i] = 0x30 + _i  # Persian digits ۰-۹
    _TRANSLATION[0x0660 + _i] = 0x30 + _i  # Arabic digits ٠-٩
# Control characters (except tab/newline which trim handles) are removed.
for _c in range(0x20):
    if _c not in (0x09, 0x0A, 0x0D):
        _TRANSLATION[_c] = None
_TRANSLATION[0x7F] = None

# Thousands separators that may appear inside numeric text cells.
_SEPARATORS = str.maketrans({",": None, "٬": None, "،": None, " ": None, "\u200c": None})


class NormalizationError(ValueError):
    """Raised when a cell cannot be normalized safely (fail loud, P-09)."""


def normalize_fa(text: str) -> str:
    """Normalize Persian text: letters, digits, invisible chars, trim (P-04).

    Idempotent: ``normalize_fa(normalize_fa(x)) == normalize_fa(x)``. The
    zero-width non-joiner (U+200C, the Persian half-space) is preserved because
    it is linguistically meaningful; only invisible *format* controls are dropped.
    """
    cleaned = text.translate(_TRANSLATION)
    return cleaned.strip()


def normalize_code(value: object, *, row: int, field: str) -> str:
    """Return an account/note code as text, preserving leading zeros (P-03, D-04).

    * ``str``  -> :func:`normalize_fa`, leading zeros and length preserved.
    * ``int``  -> exact decimal text (the canonical ledger stores codes as int).
    * integral ``float``/``Decimal`` -> exact integer text.
    * non-integral numeric, ``bool``, ``None`` -> :class:`NormalizationError`.

    A code is never silently truncated or numerified; ``'0101'`` stays ``'0101'``.
    """
    if value is None or isinstance(value, bool):
        raise NormalizationError(f"row {row}: {field} is not a valid code")
    if isinstance(value, str):
        code = normalize_fa(value)
        if not code:
            raise NormalizationError(f"row {row}: {field} is empty")
        return code
    if isinstance(value, int):
        return str(value)
    if isinstance(value, (float, Decimal)):
        number = decimal_from_cell(value, row=row, field=field)
        if number != number.to_integral_value():
            raise NormalizationError(
                f"row {row}: {field} must be an integer code, got {number}"
            )
        return str(int(number))
    raise NormalizationError(f"row {row}: {field} is not a valid code")


def decimal_from_cell(value: object, *, row: int, field: str) -> Decimal:
    """Decode a numeric cell to an exact :class:`Decimal` (D-04, §8).

    Floats use the shortest round-trip ``repr`` (never ``str(float)`` artifacts
    nor the exact binary expansion). Text is Persian-normalized and thousands
    separators are removed before parsing. Non-finite or non-numeric values
    raise :class:`NormalizationError`.
    """
    if value is None or isinstance(value, bool):
        raise NormalizationError(f"row {row}: {field} is required and numeric")
    if isinstance(value, Decimal):
        parsed = value
    elif isinstance(value, int):
        parsed = Decimal(value)
    elif isinstance(value, float):
        parsed = Decimal(repr(value))
    elif isinstance(value, str):
        candidate = normalize_fa(value).translate(_SEPARATORS)
        if not candidate:
            raise NormalizationError(f"row {row}: {field} is required and numeric")
        try:
            parsed = Decimal(candidate)
        except InvalidOperation as exc:
            raise NormalizationError(f"row {row}: {field} is not numeric") from exc
    else:
        raise NormalizationError(f"row {row}: {field} is not numeric")
    if not parsed.is_finite():
        raise NormalizationError(f"row {row}: {field} must be finite")
    return parsed
