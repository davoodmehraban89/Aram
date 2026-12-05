"""Display-line grouping for row-unit notes (booklet 3.1 Q0-1; ADR-045).

A note's printed total is the sum of its *display lines*, each rounded half-up
to million rial before summing (K-2, ADR-038/039). For some notes a display line
is one ledger row (e.g. the 41-row cost-of-sales composition); for others the
printed lines are *groups* of ledger rows. The canonical example is the 1404
selling/general/administrative expense note (printed 7, ledger kol 81): its
37,486 ledger rows collapse into 11 nature-of-expense lines, and the official
total 62,814,143 is the sum of those 11 individually-rounded lines — neither
round-of-sum (62,814,142) nor round-each-raw-row (62,814,740) reproduces it.

The grouping is **pack data, never guessed by the engine** (booklet §8 rule 11).
A :class:`DisplayGrouping` declares:

* ``level`` — which account-hierarchy level carries the line identity
  (``general``/``subsidiary``/``detail1``..``detail4``);
* ``prefix_length`` — how many leading characters of that level's code form the
  line key (e.g. the 4-digit nature code ``2111`` from detail2 ``2111012``);
* ``aliases`` — explicit full-code → line-key overrides, used to net allocation
  control accounts back into their nature line (e.g. ``2140011`` → ``2111``).

This module is pure domain: parsing/validation and key derivation only, no
persistence and no financial guesswork.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

#: Account-hierarchy level name -> LedgerBalance attribute carrying its code.
LEVEL_ATTR: dict[str, str] = {
    "general": "general_code",
    "subsidiary": "subsidiary_code",
    "detail1": "detail1_code",
    "detail2": "detail2_code",
    "detail3": "detail3_code",
    "detail4": "detail4_code",
}


class DisplayGroupError(ValueError):
    """Raised when a display-grouping specification is structurally invalid."""


@dataclass(frozen=True)
class DisplayGrouping:
    """A validated rule mapping a ledger row's account code to a display line."""

    level: str
    prefix_length: int
    aliases: dict[str, str] = field(default_factory=dict)

    def key(self, code: str) -> str:
        """Return the display-line key for an account-hierarchy level code.

        An explicit alias (allocation netting) wins; otherwise the leading
        ``prefix_length`` characters of the code form the key.
        """
        if code in self.aliases:
            return self.aliases[code]
        return code[: self.prefix_length]


def parse_display_grouping(raw: Any) -> DisplayGrouping:
    """Validate a pack ``display_group`` object into a :class:`DisplayGrouping`.

    Raises :class:`DisplayGroupError` on any structural defect; never coerces a
    malformed rule into a silent default (P-09).
    """
    if not isinstance(raw, dict):
        raise DisplayGroupError("display_group must be an object")
    level = str(raw.get("level", "")).strip()
    if level not in LEVEL_ATTR:
        raise DisplayGroupError(f"display_group level {level!r} not in {sorted(LEVEL_ATTR)}")
    prefix = raw.get("prefix_length")
    if not isinstance(prefix, int) or isinstance(prefix, bool) or prefix < 1:
        raise DisplayGroupError("display_group prefix_length must be a positive integer")
    aliases_raw = raw.get("aliases", {})
    if not isinstance(aliases_raw, dict):
        raise DisplayGroupError("display_group aliases must be an object")
    aliases: dict[str, str] = {}
    for full, group in aliases_raw.items():
        full_s = str(full).strip()
        group_s = str(group).strip()
        if not full_s or not group_s:
            raise DisplayGroupError("display_group aliases need non-empty code and key")
        aliases[full_s] = group_s
    return DisplayGrouping(level=level, prefix_length=prefix, aliases=aliases)


__all__ = ["DisplayGrouping", "DisplayGroupError", "LEVEL_ATTR", "parse_display_grouping"]
