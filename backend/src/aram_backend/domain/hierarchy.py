"""Evidence-based account hierarchy mapping: ledger <-> Pilot (D-10, OD-01).

The booklet OD-01 default (map T1..T4 to general..detail4 in order and expect
their concatenation to equal the ``حساب`` column) is **refuted by the canonical
data**: a read-only probe of all 252898 rows of source_1404.xlsx found 0 matches.

What the data actually shows (ADR-014):
* ``kol``  -> 2-digit general account (``general_code``).
* ``حساب`` -> 4-digit subsidiary account (``subsidiary_code``); it is the leaf,
  not a concatenation of the T-codes.
* ``T1_CODE..T4_CODE`` -> auxiliary detail dimensions (``detail1..4_code``),
  preserved as text but not part of the canonical account identity.
* ``AccountId`` is unreliable (only ~77% equal ``kol + حساب``) and is NOT used.

The canonical account full code is therefore ``general_code + subsidiary_code``
(``kol + حساب``). The verifiable invariant is that for 100% of rows the
subsidiary segment equals ``حساب`` and the general segment equals ``kol``.
"""

from __future__ import annotations

from dataclasses import dataclass

from aram_backend.domain.normalization import normalize_code


@dataclass(frozen=True)
class AccountLevels:
    """Six text levels of the Pilot hierarchy (P-03: codes are always text)."""

    general_code: str = ""
    subsidiary_code: str = ""
    detail1_code: str = ""
    detail2_code: str = ""
    detail3_code: str = ""
    detail4_code: str = ""

    def as_tuple(self) -> tuple[str, str, str, str, str, str]:
        return (
            self.general_code,
            self.subsidiary_code,
            self.detail1_code,
            self.detail2_code,
            self.detail3_code,
            self.detail4_code,
        )


def ledger_to_pilot(
    *,
    kol: object,
    hesab: object,
    t1: object = None,
    t2: object = None,
    t3: object = None,
    t4: object = None,
    row: int = 0,
) -> AccountLevels:
    """Map a canonical ledger row to Pilot levels (ADR-014).

    ``kol`` -> general, ``حساب`` -> subsidiary, ``T1..T4`` -> detail1..4.
    Empty/``None`` auxiliary codes become the empty string; codes keep their
    text form and leading zeros (P-03).
    """
    general = normalize_code(kol, row=row, field="kol") if kol not in (None, "") else ""
    subsidiary = normalize_code(hesab, row=row, field="حساب")
    details = [
        normalize_code(t, row=row, field=f"T{i}_CODE") if t not in (None, "") else ""
        for i, t in enumerate((t1, t2, t3, t4), start=1)
    ]
    return AccountLevels(
        general_code=general,
        subsidiary_code=subsidiary,
        detail1_code=details[0],
        detail2_code=details[1],
        detail3_code=details[2],
        detail4_code=details[3],
    )


def pilot_to_ledger(levels: AccountLevels) -> dict[str, str]:
    """Inverse mapping for the bidirectional conversion test (D-10)."""
    return {
        "kol": levels.general_code,
        "حساب": levels.subsidiary_code,
        "T1_CODE": levels.detail1_code,
        "T2_CODE": levels.detail2_code,
        "T3_CODE": levels.detail3_code,
        "T4_CODE": levels.detail4_code,
    }


def canonical_full_code(levels: AccountLevels) -> str:
    """Canonical account identity = general + subsidiary (ADR-014).

    Auxiliary detail codes are preserved on the level record but do not change
    the canonical account identity of the canonical ledger.
    """
    return levels.general_code + levels.subsidiary_code


def reconstruct_full_code(levels: AccountLevels) -> str:
    """Pilot-style concatenation of every non-empty level, in order."""
    return "".join(code for code in levels.as_tuple() if code)


def account_level(levels: AccountLevels) -> str:
    """Deepest populated level name, matching the Pilot contract vocabulary."""
    names = ("General", "Subsidiary", "Detail1", "Detail2", "Detail3", "Detail4")
    deepest = "General"
    for name, code in zip(names, levels.as_tuple(), strict=True):
        if code:
            deepest = name
    return deepest


__all__ = [
    "AccountLevels",
    "ledger_to_pilot",
    "pilot_to_ledger",
    "canonical_full_code",
    "reconstruct_full_code",
    "account_level",
]
