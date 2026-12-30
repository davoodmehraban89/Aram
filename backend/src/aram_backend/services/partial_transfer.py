"""Transactional persistence and read models for partial ledger-balance transfers."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from aram_backend.domain.partial_transfer import (
    Destination,
    SourceBalance,
    TransferPlan,
    plan_partial_transfer,
    project_allocations,
)
from aram_backend.domain.partial_transfer import TransferError as DomainTransferError
from aram_backend.models import (
    FiscalYear,
    FiscalYearStatus,
    LedgerBalance,
    LedgerBalanceTransfer,
    LedgerSourceVersion,
    MappingSourceEntry,
    MappingSourceVersion,
    User,
)
from aram_backend.services.audit import append_entry


class PartialTransferError(ValueError):
    """A requested transfer violates source, mapping, period or amount rules."""


class PartialTransferConflict(PartialTransferError):
    """An idempotency key or a concurrent writer conflicts with existing history."""


def _destination(
    entry: MappingSourceEntry, *, year_id: int, mapping_version_id: int
) -> Destination:
    return Destination(
        year_id=year_id,
        mapping_version_id=mapping_version_id,
        mapping_entry_id=entry.id,
        account_code=entry.account_code,
        note_number=entry.note_number,
        subnote_title=entry.subnote_title,
    )


def _exact_rial(value: Decimal | int) -> int:
    if type(value) is int:
        return value
    if not isinstance(value, Decimal) or value != value.to_integral_value():
        raise PartialTransferError("مانده دفتر باید عدد صحیح و دقیق ریال باشد.")
    return int(value)


def _serialize_allocations(
    session: Session, *, year_id: int, mapping_version_id: int, amounts: dict[int, int]
) -> list[dict[str, object]]:
    entries = session.scalars(
        select(MappingSourceEntry).where(
            MappingSourceEntry.year_id == year_id,
            MappingSourceEntry.mapping_version_id == mapping_version_id,
            MappingSourceEntry.id.in_(set(amounts)),
        )
    ).all()
    by_id = {entry.id: entry for entry in entries}
    if set(amounts) != set(by_id):
        raise PartialTransferError("یکی از مقصدهای ثبت‌شده در نسخه نگاشت پیدا نشد.")
    return [
        {
            "mapping_entry_id": entry_id,
            "account_code": by_id[entry_id].account_code,
            "note_number": by_id[entry_id].note_number,
            "note_title": by_id[entry_id].note_title,
            "subnote_title": by_id[entry_id].subnote_title,
            "balance_rial": str(amount),
        }
        for entry_id, amount in sorted(amounts.items())
    ]


def _source_context(
    session: Session, *, year_id: int, version_id: int, ledger_balance_id: int
) -> tuple[LedgerSourceVersion, LedgerBalance, SourceBalance, MappingSourceEntry]:
    version = session.scalar(
        select(LedgerSourceVersion).where(
            LedgerSourceVersion.id == version_id,
            LedgerSourceVersion.year_id == year_id,
        )
    )
    if version is None:
        raise PartialTransferError("نسخه دفتر متعلق به این دوره نیست.")
    balance = session.scalar(
        select(LedgerBalance)
        .where(
            LedgerBalance.id == ledger_balance_id,
            LedgerBalance.year_id == year_id,
            LedgerBalance.ledger_source_version_id == version_id,
        )
        .with_for_update()
    )
    if balance is None:
        raise PartialTransferError("ردیف دفتر متعلق به این نسخه نیست.")
    if balance.mapping_status != "matched" or balance.mapping_source_entry_id is None:
        raise PartialTransferError("ردیف حل‌نشده یا مبهم قابل انتقال نیست.")
    origin_entry = session.scalar(
        select(MappingSourceEntry).where(
            MappingSourceEntry.id == balance.mapping_source_entry_id,
            MappingSourceEntry.year_id == year_id,
            MappingSourceEntry.mapping_version_id == version.mapping_version_id,
        )
    )
    if origin_entry is None:
        raise PartialTransferError("مقصد اصلی ردیف در نسخه نگاشت تأییدشده پیدا نشد.")
    raw = _exact_rial(balance.closing)
    source = SourceBalance(
        ledger_source_version_id=version.id,
        ledger_row_id=balance.id,
        origin=_destination(
            origin_entry, year_id=year_id, mapping_version_id=version.mapping_version_id
        ),
        closing_rial=raw,
        mapping_status=balance.mapping_status,
    )
    return version, balance, source, origin_entry


def _load_history(
    session: Session,
    *,
    year_id: int,
    version: LedgerSourceVersion,
    balance: LedgerBalance,
    source: SourceBalance,
    origin_entry: MappingSourceEntry,
) -> tuple[list[LedgerBalanceTransfer], list[TransferPlan]]:
    records = list(session.scalars(
        select(LedgerBalanceTransfer)
        .where(
            LedgerBalanceTransfer.year_id == year_id,
            LedgerBalanceTransfer.ledger_source_version_id == version.id,
            LedgerBalanceTransfer.ledger_balance_id == balance.id,
        )
        .order_by(LedgerBalanceTransfer.id)
    ).all())
    destination_ids = {record.destination_mapping_entry_id for record in records}
    entries = {
        entry.id: entry
        for entry in session.scalars(
            select(MappingSourceEntry).where(
                MappingSourceEntry.year_id == year_id,
                MappingSourceEntry.mapping_version_id == version.mapping_version_id,
                MappingSourceEntry.id.in_(destination_ids | {origin_entry.id}),
            )
        )
    }
    if origin_entry.id not in entries or set(destination_ids) != set(entries) - {origin_entry.id}:
        raise PartialTransferError("تاریخچه انتقال به نسخه نگاشت اصلی متصل نیست.")
    plans: list[TransferPlan] = []
    for record in records:
        if record.origin_mapping_entry_id != origin_entry.id:
            raise PartialTransferError("مبدأ یکی از انتقال‌های قبلی با ردیف دفتر سازگار نیست.")
        destination = _destination(
            entries[record.destination_mapping_entry_id],
            year_id=year_id,
            mapping_version_id=version.mapping_version_id,
        )
        plans.append(
            TransferPlan(
                source=source,
                destination=destination,
                amount_rial=record.amount_rial,
                request_key=record.request_key,
                reason=record.reason,
                evidence=record.evidence,
            )
        )
    return records, plans


def _transfer_json(record: LedgerBalanceTransfer) -> dict[str, object]:
    return {
        "transfer_id": record.id,
        "request_key": record.request_key,
        "amount_rial": str(record.amount_rial),
        "origin_mapping_entry_id": record.origin_mapping_entry_id,
        "origin_delta_rial": str(record.origin_delta_rial),
        "destination_mapping_entry_id": record.destination_mapping_entry_id,
        "destination_delta_rial": str(record.destination_delta_rial),
        "reason": record.reason,
        "evidence": record.evidence,
        "actor_user_id": record.actor_user_id,
        "created_at": record.created_at.isoformat() if record.created_at else None,
    }


def create_partial_transfer(
    session: Session,
    *,
    year_id: int,
    version_id: int,
    ledger_balance_id: int,
    destination_mapping_entry_id: int,
    amount_rial: int,
    request_key: str,
    reason: str,
    evidence: str,
    user: User,
) -> dict[str, object]:
    """Persist one atomic, immutable pair of signed transfer legs.

    The SQLite writer barrier and PostgreSQL fiscal-year row lock serialize
    requests before replay and free-balance calculation.
    """
    request_key = request_key.strip()
    reason = reason.strip()
    evidence = evidence.strip()
    if not request_key.strip() or len(request_key) > 128:
        raise PartialTransferError("کلید درخواست انتقال نامعتبر است.")
    if not reason.strip() or len(reason) > 2000:
        raise PartialTransferError("دلیل انتقال الزامی است و حداکثر ۲۰۰۰ نویسه دارد.")
    if not evidence.strip() or len(evidence) > 2000:
        raise PartialTransferError("مستند انتقال الزامی است و حداکثر ۲۰۰۰ نویسه دارد.")
    if type(amount_rial) is not int or amount_rial <= 0:
        raise PartialTransferError("مبلغ انتقال باید عدد صحیح مثبت ریال باشد.")

    if session.get_bind().dialect.name == "sqlite":
        generation = session.execute(
            text(
                "UPDATE workspace_writer_barrier SET generation = generation + 1 "
                "WHERE id = 1 RETURNING generation"
            )
        ).scalar_one_or_none()
        if generation is None:
            raise PartialTransferConflict("قفل هم‌زمانی ثبت انتقال در دسترس نیست.")

    year = session.scalar(
        select(FiscalYear)
        .where(FiscalYear.id == year_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if year is None or year.year != 1404:
        raise PartialTransferError("انتقال فقط برای دوره مالی ۱۴۰۴ پشتیبانی می‌شود.")

    version, balance, source, origin_entry = _source_context(
        session, year_id=year_id, version_id=version_id, ledger_balance_id=ledger_balance_id
    )
    destination_entry = session.scalar(
        select(MappingSourceEntry).where(
            MappingSourceEntry.id == destination_mapping_entry_id,
            MappingSourceEntry.year_id == year_id,
            MappingSourceEntry.mapping_version_id == version.mapping_version_id,
        )
    )
    if destination_entry is None:
        raise PartialTransferError("مقصد باید از همان دوره و همان نسخه نگاشت تأییدشده باشد.")
    destination = _destination(
        destination_entry, year_id=year_id, mapping_version_id=version.mapping_version_id
    )

    existing_key = session.scalar(
        select(LedgerBalanceTransfer).where(
            LedgerBalanceTransfer.year_id == year_id,
            LedgerBalanceTransfer.request_key == request_key,
        )
    )
    if existing_key is not None and (
        existing_key.actor_user_id != user.id
        or existing_key.ledger_source_version_id != version_id
        or existing_key.ledger_balance_id != ledger_balance_id
        or existing_key.destination_mapping_entry_id != destination_mapping_entry_id
        or existing_key.amount_rial != amount_rial
        or existing_key.reason != reason
        or existing_key.evidence != evidence
    ):
        raise PartialTransferConflict("کلید درخواست قبلاً برای انتقال دیگری مصرف شده است.")

    records, prior = _load_history(
        session,
        year_id=year_id,
        version=version,
        balance=balance,
        source=source,
        origin_entry=origin_entry,
    )
    try:
        decision = plan_partial_transfer(
            source,
            destination,
            amount_rial=amount_rial,
            request_key=request_key,
            reason=reason,
            evidence=evidence,
            prior=prior,
        )
    except DomainTransferError as exc:
        raise PartialTransferError(str(exc)) from exc

    if decision.replayed:
        record = existing_key
        if record is None:
            raise PartialTransferConflict("رسید تکراری انتقال پیدا نشد.")
        final_plans = prior
    else:
        if year.status is not FiscalYearStatus.DRAFT:
            raise PartialTransferConflict("ثبت انتقال فقط در دوره پیش‌نویس مجاز است.")
        origin_delta, destination_delta = decision.plan.legs
        record = LedgerBalanceTransfer(
            year_id=year_id,
            ledger_source_version_id=version.id,
            ledger_balance_id=balance.id,
            origin_mapping_entry_id=origin_delta[0],
            destination_mapping_entry_id=destination_delta[0],
            actor_user_id=user.id,
            amount_rial=amount_rial,
            origin_delta_rial=origin_delta[1],
            destination_delta_rial=destination_delta[1],
            request_key=request_key,
            reason=reason.strip(),
            evidence=evidence.strip(),
        )
        session.add(record)
        session.flush()
        records.append(record)
        final_plans = [*prior, decision.plan]
        append_entry(
            session,
            action="ledger_balance.partial_transfer",
            actor=user.username,
            year_id=year_id,
            payload={
                "transfer_id": record.id,
                "ledger_source_version_id": version.id,
                "ledger_balance_id": balance.id,
                "origin_mapping_entry_id": origin_delta[0],
                "destination_mapping_entry_id": destination_delta[0],
                "amount_rial": amount_rial,
                "request_key": request_key,
                "reason": reason.strip(),
                "evidence": evidence.strip(),
            },
            retain_payload=True,
        )

    allocations = project_allocations(source, final_plans)
    return {
        **_transfer_json(record),
        "replayed": decision.replayed,
        "raw_closing_rial": str(source.closing_rial),
        "remaining_rial": str(decision.remaining_rial),
        "allocations": _serialize_allocations(
            session,
            year_id=year_id,
            mapping_version_id=version.mapping_version_id,
            amounts=allocations,
        ),
    }


def list_partial_transfers(
    session: Session, *, year_id: int, version_id: int, ledger_balance_id: int
) -> dict[str, object]:
    version, balance, source, origin_entry = _source_context(
        session, year_id=year_id, version_id=version_id, ledger_balance_id=ledger_balance_id
    )
    records, plans = _load_history(
        session,
        year_id=year_id,
        version=version,
        balance=balance,
        source=source,
        origin_entry=origin_entry,
    )
    amounts = project_allocations(source, plans)
    remaining = abs(source.closing_rial) - sum(plan.amount_rial for plan in plans)
    return {
        "year_id": year_id,
        "ledger_source_version_id": version.id,
        "ledger_balance_id": balance.id,
        "source_row": balance.source_row,
        "raw_closing_rial": str(source.closing_rial),
        "remaining_rial": str(remaining),
        "allocations": _serialize_allocations(
            session,
            year_id=year_id,
            mapping_version_id=version.mapping_version_id,
            amounts=amounts,
        ),
        "transfers": [_transfer_json(record) for record in records],
    }


__all__ = [
    "PartialTransferError",
    "PartialTransferConflict",
    "create_partial_transfer",
    "list_partial_transfers",
    "list_mapping_destinations",
]


def list_mapping_destinations(
    session: Session,
    *,
    year_id: int,
    mapping_version_id: int,
    query: str = "",
    offset: int = 0,
    limit: int = 50,
) -> dict[str, object]:
    """Search complete destination entries in the exact confirmed mapping version."""
    version = session.scalar(
        select(MappingSourceVersion).where(
            MappingSourceVersion.id == mapping_version_id,
            MappingSourceVersion.year_id == year_id,
        )
    )
    if version is None:
        raise PartialTransferError("نسخه نگاشت متعلق به این دوره نیست.")
    if offset < 0 or not 1 <= limit <= 100 or len(query) > 128:
        raise PartialTransferError("محدوده جستجوی مقصد معتبر نیست.")
    filters = [
        MappingSourceEntry.year_id == year_id,
        MappingSourceEntry.mapping_version_id == mapping_version_id,
        MappingSourceEntry.account_code != "",
        MappingSourceEntry.note_number != "",
        ~MappingSourceEntry.account_code.like("#%"),
        ~MappingSourceEntry.note_number.like("#%"),
        ~MappingSourceEntry.subnote_title.like("#%"),
    ]
    term = query.strip()
    if term:
        pattern = f"%{term}%"
        filters.append(
            or_(
                MappingSourceEntry.account_code.ilike(pattern),
                MappingSourceEntry.note_number.ilike(pattern),
                MappingSourceEntry.note_title.ilike(pattern),
                MappingSourceEntry.subnote_title.ilike(pattern),
            )
        )
    total = session.scalar(
        select(func.count()).select_from(MappingSourceEntry).where(*filters)
    )
    entries = session.scalars(
        select(MappingSourceEntry)
        .where(*filters)
        .order_by(
            MappingSourceEntry.account_code,
            MappingSourceEntry.note_number,
            MappingSourceEntry.source_row,
        )
        .offset(offset)
        .limit(limit)
    ).all()
    return {
        "mapping_version_id": version.id,
        "total": int(total or 0),
        "offset": offset,
        "limit": limit,
        "entries": [
            {
                "id": entry.id,
                "source_row": entry.source_row,
                "account_code": entry.account_code,
                "note_number": entry.note_number,
                "note_title": entry.note_title,
                "subnote_title": entry.subnote_title,
            }
            for entry in entries
        ],
    }


