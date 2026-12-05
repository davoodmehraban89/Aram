"""Documented manual inputs with two-person approval (B1-09/F1-03; ADR-043).

Owner/analyst figures absent from every ledger (gas volumes, category splits,
cost-nature allocations, tax paid, restatement deltas, narratives) enter the
product only here — never an estimate (§8 rules 11/13). The workflow is:

* a **maker** (preparer) creates a ``pending`` input citing reason + evidence;
* a **different checker** (reviewer) approves it — the maker can never approve
  their own input (separation of duties, the core of F1-03);
* a rejected input is re-submitted as a new ``version``; approved inputs are
  immutable in place.

Every step writes a hash-chained audit entry. The engines consume only
``approved`` inputs via :func:`approved_inputs`; a pending/rejected/absent input
is undetermined and blocks note approval (§8 rule 13). Amounts are signed million
rial integers (the display unit, K-2); company-specific values are data, not code.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aram_backend.models import FiscalYear, ManualInput
from aram_backend.services.audit import append_entry


class ManualInputError(ValueError):
    """Raised when a manual-input operation is attempted on an invalid state."""


#: Allowed provenance values (Q2). ``official_workbook_fixture`` is TEST/DEMO only.
_PROVENANCES = frozenset({"owner_document", "signed_confirmation", "official_workbook_fixture"})

#: Provenance that real-mode year approval rejects (golden/demo transcription).
FIXTURE_PROVENANCE = "official_workbook_fixture"


def _next_version(session: Session, year_id: int, key: str) -> int:
    current = session.scalar(
        select(func.max(ManualInput.version)).where(
            ManualInput.year_id == year_id, ManualInput.key == key
        )
    )
    return (current or 0) + 1


def create_manual_input(
    session: Session,
    year_id: int,
    *,
    key: str,
    reason: str,
    evidence: str,
    created_by: str,
    value_mr: int | None = None,
    value_text: str | None = None,
    provenance: str = "owner_document",
) -> ManualInput:
    """Create a pending manual input (maker step). Exactly one value is required.

    ``provenance`` defaults to ``owner_document`` (real evidence). The value
    ``official_workbook_fixture`` marks a golden/demo transcription that real-mode
    year approval rejects (Q2); ``signed_confirmation`` is an owner attestation.
    """
    year = session.get(FiscalYear, year_id)
    if year is None:
        raise ManualInputError(f"fiscal year {year_id} does not exist")
    key = key.strip()
    if not key:
        raise ManualInputError("manual input: key required")
    if (value_mr is None) == (value_text is None):
        raise ManualInputError("manual input: exactly one of value_mr / value_text required")
    if value_mr is not None and (not isinstance(value_mr, int) or isinstance(value_mr, bool)):
        raise ManualInputError("manual input: value_mr must be an integer")
    if value_text is not None and not value_text.strip():
        raise ManualInputError("manual input: value_text must be non-empty")
    reason = reason.strip()
    evidence = evidence.strip()
    if not reason:
        raise ManualInputError(f"manual input {key}: reason required (no silent inputs)")
    if not evidence:
        raise ManualInputError(f"manual input {key}: evidence citation required")
    if not created_by.strip():
        raise ManualInputError(f"manual input {key}: created_by (maker) required")
    if provenance not in _PROVENANCES:
        raise ManualInputError(f"manual input {key}: unknown provenance {provenance!r}")

    record = ManualInput(
        year_id=year_id,
        key=key,
        value_mr=value_mr,
        value_text=value_text.strip() if value_text is not None else None,
        reason=reason,
        evidence=evidence,
        status="pending",
        created_by=created_by.strip(),
        version=_next_version(session, year_id, key),
        provenance=provenance,
    )
    session.add(record)
    session.flush()
    append_entry(
        session,
        action="manual_input.create",
        actor=record.created_by,
        year_id=year_id,
        payload={"input_id": record.id, "key": key, "version": record.version},
    )
    return record


def approve_manual_input(session: Session, input_id: int, *, approved_by: str) -> ManualInput:
    """Approve a pending input (checker step). The checker must differ from the maker."""
    record = session.get(ManualInput, input_id)
    if record is None:
        raise ManualInputError(f"manual input {input_id} does not exist")
    if record.status != "pending":
        raise ManualInputError(f"only a pending input can be approved (current: {record.status})")
    approved_by = approved_by.strip()
    if not approved_by:
        raise ManualInputError("manual input: approved_by (checker) required")
    if approved_by == record.created_by:
        raise ManualInputError(
            "two-person approval: the checker must differ from the maker "
            f"({record.created_by!r} cannot approve their own input)"
        )
    record.status = "approved"
    record.approved_by = approved_by
    session.flush()
    append_entry(
        session,
        action="manual_input.approve",
        actor=approved_by,
        year_id=record.year_id,
        payload={"input_id": record.id, "key": record.key, "version": record.version},
    )
    return record


def reject_manual_input(
    session: Session, input_id: int, *, rejected_by: str, reason: str
) -> ManualInput:
    """Reject a pending input; the maker re-submits a new version."""
    record = session.get(ManualInput, input_id)
    if record is None:
        raise ManualInputError(f"manual input {input_id} does not exist")
    if record.status != "pending":
        raise ManualInputError(f"only a pending input can be rejected (current: {record.status})")
    if not rejected_by.strip():
        raise ManualInputError("manual input: rejected_by required")
    if not reason.strip():
        raise ManualInputError("manual input: rejection reason required")
    record.status = "rejected"
    session.flush()
    append_entry(
        session,
        action="manual_input.reject",
        actor=rejected_by.strip(),
        year_id=record.year_id,
        payload={"input_id": record.id, "key": record.key, "reason": reason.strip()},
    )
    return record


def approved_inputs(session: Session, year_id: int) -> dict[str, int | str]:
    """Latest approved value per key for a year (what the engines consume).

    Only ``approved`` inputs are returned; for a key with several versions the
    highest approved version wins. Pending/rejected/absent keys are omitted, so
    the caller treats them as undetermined (never zero — §8 rule 13).
    """
    rows = session.scalars(
        select(ManualInput)
        .where(ManualInput.year_id == year_id, ManualInput.status == "approved")
        .order_by(ManualInput.key, ManualInput.version)
    ).all()
    out: dict[str, int | str] = {}
    for record in rows:  # ascending version: the last approved version per key wins
        value = record.value_mr if record.value_mr is not None else record.value_text
        # The exactly-one-value constraint guarantees a non-None value here.
        assert value is not None
        out[record.key] = value
    return out


def load_manual_input_fixtures(
    session: Session,
    year_id: int,
    entries: list[dict[str, object]],
    *,
    maker: str,
    checker: str,
) -> list[ManualInput]:
    """Load golden/demo fixture inputs through the real two-person workflow (Q2).

    Each entry is created ``pending`` by ``maker`` then approved by ``checker``
    (who must differ — separation of duties). Entries default to the
    ``official_workbook_fixture`` provenance, so a real year cannot be approved on
    them. Returns the approved records in input order. This is the golden/demo
    path only; it never bypasses the maker/checker rule.
    """
    maker = maker.strip()
    checker = checker.strip()
    if not maker or not checker:
        raise ManualInputError("fixture load: maker and checker required")
    if maker == checker:
        raise ManualInputError("fixture load: maker and checker must differ (two-person rule)")
    out: list[ManualInput] = []
    for entry in entries:
        key = str(entry["key"])
        value_mr = entry.get("value_mr")
        value_text = entry.get("value_text")
        record = create_manual_input(
            session,
            year_id,
            key=key,
            reason=str(entry.get("reason", "official-workbook fixture (golden/demo)")),
            evidence=str(entry.get("evidence", "official workbook")),
            created_by=maker,
            value_mr=int(value_mr) if isinstance(value_mr, int) else None,
            value_text=str(value_text) if value_text is not None else None,
            provenance=str(entry.get("provenance", FIXTURE_PROVENANCE)),
        )
        out.append(approve_manual_input(session, record.id, approved_by=checker))
    return out


def fixture_inputs(session: Session, year_id: int) -> list[ManualInput]:
    """Approved inputs transcribed from the official workbook (TEST/DEMO only)."""
    return list(
        session.scalars(
            select(ManualInput).where(
                ManualInput.year_id == year_id,
                ManualInput.status == "approved",
                ManualInput.provenance == FIXTURE_PROVENANCE,
            )
        ).all()
    )


def assert_no_fixture_inputs(session: Session, year_id: int) -> None:
    """Real-mode guard: reject year approval if any approved input is a fixture.

    Booklet 3.1 §3 Q2: ``official_workbook_fixture`` inputs are golden/demo only.
    A real year must not be approved on transcribed official figures — real owner
    evidence (``owner_document`` / ``signed_confirmation``) is required. Raises
    :class:`ManualInputError` listing the offending keys; never mutates state.
    """
    bad = fixture_inputs(session, year_id)
    if bad:
        keys = sorted({r.key for r in bad})
        raise ManualInputError(
            "real-mode approval rejected: official-workbook fixture inputs present "
            f"(TEST/DEMO only); replace with real owner evidence: {keys}"
        )


__all__ = [
    "ManualInputError",
    "FIXTURE_PROVENANCE",
    "create_manual_input",
    "approve_manual_input",
    "reject_manual_input",
    "approved_inputs",
    "load_manual_input_fixtures",
    "fixture_inputs",
    "assert_no_fixture_inputs",
]
