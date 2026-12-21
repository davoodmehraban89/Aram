"""Conservative resolution of 1404 ledger rows against one immutable mapping version."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from aram_backend.domain.normalization import normalize_fa


class MappingResolutionStatus(StrEnum):
    MATCHED = "matched"
    INCOMPLETE = "incomplete"
    UNMATCHED = "unmatched"
    AMBIGUOUS = "ambiguous"


@dataclass(frozen=True)
class MappingCandidate:
    id: int
    source_row: int
    account_code: str
    entry_type: str
    t1_code: str | None
    t4_code: str | None
    cap_class: str | None
    note_number: str | None
    note_title: str | None
    subnote_title: str | None


@dataclass(frozen=True)
class MappingResolution:
    status: MappingResolutionStatus
    candidate_ids: tuple[int, ...]
    candidate_source_rows: tuple[int, ...]
    entry: MappingCandidate | None


def _code(value: str | None) -> str:
    return normalize_fa(value or "").strip()


def _kind(value: str | None) -> str:
    return _code(value).upper()


def _text(value: str | None) -> str:
    return " ".join(normalize_fa(value or "").split()).casefold()


class MappingResolver:
    """Resolve exact account/type keys plus explicit blank-discriminator wildcards.

    No specificity ranking is invented: if more than one source row is compatible,
    the result is ambiguous and every candidate is returned in physical source order.
    """

    def __init__(self, candidates: Iterable[MappingCandidate]) -> None:
        by_account_type: dict[tuple[str, str], list[MappingCandidate]] = defaultdict(list)
        for candidate in candidates:
            key = (_code(candidate.account_code), _kind(candidate.entry_type))
            if key[0] and key[1]:
                by_account_type[key].append(candidate)
        self._by_account_type = {
            key: tuple(sorted(rows, key=lambda row: (row.source_row, row.id)))
            for key, rows in by_account_type.items()
        }

    def resolve(
        self,
        *,
        account_code: str | None,
        entry_type: str | None,
        t1_code: str | None,
        t4_code: str | None,
        cap_class: str | None,
    ) -> MappingResolution:
        account = _code(account_code)
        kind = _kind(entry_type)
        if not account or not kind:
            return MappingResolution(MappingResolutionStatus.UNMATCHED, (), (), None)

        t1 = _code(t1_code)
        t4 = _code(t4_code)
        cap = _text(cap_class)
        matches: list[MappingCandidate] = []
        for candidate in self._by_account_type.get((account, kind), ()):
            if candidate.t1_code and _code(candidate.t1_code) != t1:
                continue
            if candidate.t4_code and _code(candidate.t4_code) != t4:
                continue
            if candidate.cap_class and _text(candidate.cap_class) != cap:
                continue
            matches.append(candidate)

        candidate_ids = tuple(row.id for row in matches)
        source_rows = tuple(row.source_row for row in matches)
        if not matches:
            status = MappingResolutionStatus.UNMATCHED
            entry = None
        elif len(matches) > 1:
            status = MappingResolutionStatus.AMBIGUOUS
            entry = None
        elif not _code(matches[0].note_number) or any(
            _code(value).startswith("#")
            for value in (matches[0].note_number, matches[0].note_title, matches[0].subnote_title)
        ):
            status = MappingResolutionStatus.INCOMPLETE
            entry = matches[0]
        else:
            status = MappingResolutionStatus.MATCHED
            entry = matches[0]
        return MappingResolution(status, candidate_ids, source_rows, entry)
