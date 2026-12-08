"""Approval precondition: current evaluated inputs must match latest build attestation."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from aram_backend.domain.adjustment import Adjustment
from aram_backend.models import FinancialStatement, FiscalYear, MappingRule, NoteDefinition
from aram_backend.services.build_manifest import capture_build_manifest, verify_manifest
from aram_backend.services.statement_build import _latest_balances


def stale_build_reason(session: Session, year: FiscalYear) -> str | None:
    statements = session.scalars(
        select(FinancialStatement)
        .where(FinancialStatement.year_id == year.id)
        .order_by(FinancialStatement.version.desc())
    ).all()
    latest: dict[str, FinancialStatement] = {}
    for statement in statements:
        latest.setdefault(statement.statement_type, statement)
    if not latest:
        return "build_attestation_missing"
    for statement in latest.values():
        manifest = (statement.presentation_json or {}).get("build_manifest")
        if not isinstance(manifest, dict):
            return "build_attestation_missing"
        try:
            if not verify_manifest(manifest):
                return "build_attestation_invalid"
            inputs = manifest["inputs"]
            # Reconstruct documented build arguments, never silently discard adjustments.
            adjustments = tuple(Adjustment(**item) for item in inputs["adjustments"])
            from aram_backend.services.statement_build import SECTION_POLICY

            actual = capture_build_manifest(
                session,
                year,
                _latest_balances(session, year.id),
                list(
                    session.scalars(select(NoteDefinition).where(NoteDefinition.year_id == year.id))
                ),
                list(session.scalars(select(MappingRule).where(MappingRule.year_id == year.id))),
                adjustments,
                tuple(inputs["statement_types"]),
                SECTION_POLICY,
            )
        except (KeyError, TypeError, ValueError):
            return "build_attestation_invalid"
        if actual["sha256"] != manifest["sha256"]:
            return "build_inputs_changed"
    return None
