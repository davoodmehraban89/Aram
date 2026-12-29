"""Exact-rial paired transfer plan for one immutable source balance.

This is a pure projection, not a database write or accounting approval. The
caller must load source and destination identities from the same confirmed
mapping version, serialize writers, and persist the pair atomically.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

_MIN_RIAL = -(2**63)
_MAX_RIAL = 2**63 - 1


class TransferError(ValueError):
    """Invalid or inconsistent partial balance transfer."""


@dataclass(frozen=True)
class Destination:
    year_id: int
    mapping_version_id: int
    mapping_entry_id: int
    account_code: str
    note_number: str
    subnote_title: str


@dataclass(frozen=True)
class SourceBalance:
    ledger_source_version_id: int
    ledger_row_id: int
    origin: Destination
    closing_rial: int
    mapping_status: str = "matched"


@dataclass(frozen=True)
class TransferPlan:
    source: SourceBalance
    destination: Destination
    amount_rial: int
    request_key: str
    reason: str
    evidence: str

    @property
    def legs(self) -> tuple[tuple[int, int], tuple[int, int]]:
        """Stable mapping-entry ID and signed overlay delta, origin first."""
        signed = self.amount_rial if self.source.closing_rial > 0 else -self.amount_rial
        return (
            (self.source.origin.mapping_entry_id, -signed),
            (self.destination.mapping_entry_id, signed),
        )


@dataclass(frozen=True)
class TransferDecision:
    plan: TransferPlan
    replayed: bool
    remaining_rial: int


def _positive_id(value: int) -> bool:
    return type(value) is int and value > 0


def _validate_destination(destination: Destination) -> None:
    if not all(
        _positive_id(value)
        for value in (
            destination.year_id,
            destination.mapping_version_id,
            destination.mapping_entry_id,
        )
    ):
        raise TransferError("destination identity is missing or invalid")
    if (
        not destination.account_code.strip()
        or not destination.note_number.strip()
        or any(
            value.strip().startswith("#")
            for value in (
                destination.account_code,
                destination.note_number,
                destination.subnote_title,
            )
        )
    ):
        raise TransferError("destination mapping is incomplete")


def _validate_source(source: SourceBalance) -> None:
    _validate_destination(source.origin)
    if not _positive_id(source.ledger_source_version_id) or not _positive_id(source.ledger_row_id):
        raise TransferError("source identity is missing or invalid")
    if source.mapping_status != "matched":
        raise TransferError("unresolved source cannot be allocated")
    if (
        type(source.closing_rial) is not int
        or not _MIN_RIAL <= source.closing_rial <= _MAX_RIAL
    ):
        raise TransferError("source balance must be an exact signed rial integer")


def _validate_plan(plan: TransferPlan) -> None:
    _validate_source(plan.source)
    _validate_destination(plan.destination)
    origin = plan.source.origin
    destination = plan.destination
    if (
        origin.year_id != destination.year_id
        or origin.mapping_version_id != destination.mapping_version_id
    ):
        raise TransferError("destination belongs to another period or mapping version")
    if origin.mapping_entry_id == destination.mapping_entry_id:
        raise TransferError("source and destination must differ")
    if type(plan.amount_rial) is not int or not 0 < plan.amount_rial <= _MAX_RIAL:
        raise TransferError("transfer must be a positive exact rial integer")
    if not plan.request_key.strip() or len(plan.request_key) > 128:
        raise TransferError("valid request key required")
    if not plan.reason.strip() or not plan.evidence.strip():
        raise TransferError("reason and evidence required")


def _history(source: SourceBalance, prior: Iterable[TransferPlan]) -> tuple[TransferPlan, ...]:
    _validate_source(source)
    history = tuple(prior)
    keys: set[str] = set()
    for plan in history:
        _validate_plan(plan)
        if plan.source != source:
            raise TransferError("transfer history belongs to another source")
        if plan.request_key in keys:
            raise TransferError("duplicate request in transfer history")
        keys.add(plan.request_key)
    if sum(plan.amount_rial for plan in history) > abs(source.closing_rial):
        raise TransferError("transfer history exceeds raw source balance")
    return history


def plan_partial_transfer(
    source: SourceBalance,
    destination: Destination,
    *,
    amount_rial: int,
    request_key: str,
    reason: str,
    evidence: str,
    prior: Iterable[TransferPlan] = (),
) -> TransferDecision:
    """Derive two balanced legs from the original source's still-free magnitude.

    This plan never mutates the source row. Exact replays do not create a second
    pair. Cross-row request-key uniqueness and concurrent safety are additional
    persistence-layer obligations, not provided by this pure function.
    """
    plan = TransferPlan(source, destination, amount_rial, request_key, reason, evidence)
    _validate_plan(plan)
    history = _history(source, prior)
    free = abs(source.closing_rial) - sum(item.amount_rial for item in history)
    for existing in history:
        if existing.request_key == request_key:
            if existing != plan:
                raise TransferError("request key was used for a different transfer")
            return TransferDecision(existing, True, free)
    if amount_rial > free:
        raise TransferError("transfer exceeds free source balance")
    return TransferDecision(plan, False, free - amount_rial)


def project_allocations(
    source: SourceBalance, transfers: Iterable[TransferPlan]
) -> dict[int, int]:
    """Apply validated overlay legs once; preserve signed totals exactly."""
    history = _history(source, transfers)
    amounts = {source.origin.mapping_entry_id: source.closing_rial}
    for plan in history:
        for destination_id, delta in plan.legs:
            amounts[destination_id] = amounts.get(destination_id, 0) + delta
    return amounts
