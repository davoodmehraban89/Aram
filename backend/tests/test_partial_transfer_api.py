"""Normal API persistence tests for exact, atomic partial-balance transfers."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session, sessionmaker

from aram_backend.models import (
    LedgerBalance,
    LedgerBalanceTransfer,
    MappingSourceEntry,
    User,
)
from aram_backend.services.partial_transfer import (
    PartialTransferError,
    create_partial_transfer,
)
from test_ledger_source_api import create_mapping_version, create_year, source_bytes
from test_workspace_api import _engine

pytest_plugins = ("test_workspace_api",)


def _prepare_source(
    client,
    *,
    opening: str = "0",
    closing: str = "-1000",
    debit: str = "0",
    credit: str = "1000",
    code: str = "TRANSFER",
):
    year_id = create_year(client, code=code)
    mapping_version_id = create_mapping_version(client, year_id)
    content = source_bytes(
        opening=opening, debit=debit, credit=credit, closing=closing
    )
    preview = client.post(
        f"/api/v1/years/{year_id}/ledger-source/preview",
        data={"mapping_version_id": str(mapping_version_id)},
        files={
            "file": (
                "source_1404.xlsx",
                content,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert preview.status_code == 200, preview.text
    payload = preview.json()
    confirmed = client.post(
        f"/api/v1/years/{year_id}/ledger-source/confirm",
        data={
            "preview_id": payload["preview_id"],
            "file_sha256": payload["file_sha256"],
            "mapping_version_id": str(mapping_version_id),
            "request_key": f"{code.lower()}-ledger-confirm",
            "acknowledge_warnings": "false",
        },
        files={
            "file": (
                "source_1404.xlsx",
                content,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    version_id = confirmed.json()["ledger_source_version_id"]
    page = client.get(
        f"/api/v1/years/{year_id}/ledger-source/versions/{version_id}/rows",
        params={"status": "matched", "limit": 10},
    )
    assert page.status_code == 200, page.text
    [row] = page.json()["rows"]
    with Session(_engine()) as db:
        destination = db.scalar(
            select(MappingSourceEntry).where(
                MappingSourceEntry.year_id == year_id,
                MappingSourceEntry.mapping_version_id == mapping_version_id,
                MappingSourceEntry.account_code == "009999",
            )
        )
        assert destination is not None
        destination_id = destination.id
    return year_id, mapping_version_id, version_id, row, destination_id


def _transfer_path(year_id: int, version_id: int, row_id: int) -> str:
    return (
        f"/api/v1/years/{year_id}/ledger-source/versions/{version_id}"
        f"/rows/{row_id}/transfers"
    )


def test_debt_transfer_replay_overdraw_and_raw_ledger_immutability(draft_client):
    year_id, _, version_id, row, destination_id = _prepare_source(draft_client)
    path = _transfer_path(year_id, version_id, row["id"])
    request = {
        "destination_mapping_entry_id": destination_id,
        "amount_rial": "300",
        "request_key": "debt-300-transfer",
        "reason": "اصلاح تخصیص مانده بدهی",
        "evidence": "سند آزمایشی انتقال ۳۰۰ ریال",
    }
    created = draft_client.post(path, json=request)
    assert created.status_code == 200, created.text
    result = created.json()
    assert result["replayed"] is False
    assert result["raw_closing_rial"] == "-1000"
    assert result["remaining_rial"] == "700"
    allocations = {item["mapping_entry_id"]: int(item["balance_rial"]) for item in result["allocations"]}
    assert allocations[row["mapping_source_entry_id"]] == -700
    assert allocations[destination_id] == -300
    assert len(result["allocations"]) == 2

    replay = draft_client.post(path, json=request)
    assert replay.status_code == 200, replay.text
    assert replay.json()["replayed"] is True
    assert replay.json()["transfer_id"] == result["transfer_id"]

    conflict = draft_client.post(path, json={**request, "amount_rial": 301})
    assert conflict.status_code == 409

    overdraw = draft_client.post(
        path, json={**request, "request_key": "debt-overdraw", "amount_rial": 701}
    )
    assert overdraw.status_code == 422

    visible = draft_client.get(path)
    assert visible.status_code == 200, visible.text
    assert visible.json()["remaining_rial"] == "700"
    assert len(visible.json()["transfers"]) == 1

    with Session(_engine()) as db:
        raw = db.get(LedgerBalance, row["id"])
        assert raw is not None
        assert raw.closing == Decimal("-1000")
        assert db.scalar(
            select(func.count()).select_from(LedgerBalanceTransfer).where(
                LedgerBalanceTransfer.year_id == year_id
            )
        ) == 1


def test_asset_transfer_has_positive_700_and_300_allocations(draft_client):
    year_id, _, version_id, row, destination_id = _prepare_source(
        draft_client, closing="1000", debit="1000", credit="0", code="ASSETTRANSFER"
    )
    response = draft_client.post(
        _transfer_path(year_id, version_id, row["id"]),
        json={
            "destination_mapping_entry_id": destination_id,
            "amount_rial": 300,
            "request_key": "asset-300-transfer",
            "reason": "تفکیک مانده دارایی",
            "evidence": "سند آزمایشی دارایی",
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["raw_closing_rial"] == "1000"
    assert result["remaining_rial"] == "700"
    allocations = {item["mapping_entry_id"]: item["balance_rial"] for item in result["allocations"]}
    assert allocations[row["mapping_source_entry_id"]] == "700"
    assert allocations[destination_id] == "300"


def test_sqlite_minimum_signed_balance_can_be_transferred_without_overflow(draft_client):
    minimum = -(2**63)
    maximum = 2**63 - 1
    year_id, _, version_id, row, destination_id = _prepare_source(
        draft_client,
        opening="-1",
        closing=str(minimum),
        debit="0",
        credit=str(maximum),
        code="MINIMUMSIGNED",
    )
    path = _transfer_path(year_id, version_id, row["id"])
    first = draft_client.post(
        path,
        json={
            "destination_mapping_entry_id": destination_id,
            "amount_rial": maximum,
            "request_key": "minimum-signed-max",
            "reason": "Split the signed minimum balance",
            "evidence": "Synthetic exact-rial T1",
        },
    )
    assert first.status_code == 200, first.text
    assert first.json()["remaining_rial"] == "1"

    final = draft_client.post(
        path,
        json={
            "destination_mapping_entry_id": destination_id,
            "amount_rial": "1",
            "request_key": "minimum-signed-last-rial",
            "reason": "Transfer the final rial",
            "evidence": "Synthetic exact-rial T1",
        },
    )
    assert final.status_code == 200, final.text
    assert final.json()["remaining_rial"] == "0"

    visible = draft_client.get(path)
    assert visible.status_code == 200, visible.text
    assert visible.json()["remaining_rial"] == "0"
    allocations = {
        item["mapping_entry_id"]: item["balance_rial"]
        for item in visible.json()["allocations"]
    }
    assert allocations[row["mapping_source_entry_id"]] == "0"
    assert allocations[destination_id] == str(minimum)


def test_destination_from_another_year_is_rejected(draft_client):
    year_id, _, version_id, row, _ = _prepare_source(draft_client, code="YEARONE")
    other_year = create_year(draft_client, code="YEARTWO")
    other_mapping = create_mapping_version(draft_client, other_year)
    with Session(_engine()) as db:
        other_destination = db.scalar(
            select(MappingSourceEntry).where(
                MappingSourceEntry.year_id == other_year,
                MappingSourceEntry.mapping_version_id == other_mapping,
                MappingSourceEntry.account_code == "009999",
            )
        )
        assert other_destination is not None
        other_destination_id = other_destination.id
    response = draft_client.post(
        _transfer_path(year_id, version_id, row["id"]),
        json={
            "destination_mapping_entry_id": other_destination_id,
            "amount_rial": 300,
            "request_key": "foreign-period-destination",
            "reason": "Cross-year guard",
            "evidence": "Synthetic evidence",
        },
    )
    assert response.status_code == 422


def test_one_leg_database_failure_rolls_back_the_entire_pair(draft_client):
    year_id, _, version_id, row, destination_id = _prepare_source(
        draft_client, code="ATOMICFAIL"
    )

    def corrupt_second_leg(_mapper, _connection, transfer):
        transfer.destination_delta_rial = transfer.origin_delta_rial

    event.listen(LedgerBalanceTransfer, "before_insert", corrupt_second_leg)
    try:
        response = draft_client.post(
            _transfer_path(year_id, version_id, row["id"]),
            json={
                "destination_mapping_entry_id": destination_id,
                "amount_rial": 300,
                "request_key": "atomic-failure-transfer",
                "reason": "Atomic failure",
                "evidence": "Synthetic failing constraint",
            },
        )
    finally:
        event.remove(LedgerBalanceTransfer, "before_insert", corrupt_second_leg)
    assert response.status_code == 409, response.text
    visible = draft_client.get(_transfer_path(year_id, version_id, row["id"]))
    assert visible.status_code == 200
    assert visible.json()["transfers"] == []
    assert visible.json()["remaining_rial"] == "1000"
    with Session(_engine()) as db:
        assert db.scalar(
            select(func.count()).select_from(LedgerBalanceTransfer).where(
                LedgerBalanceTransfer.year_id == year_id
            )
        ) == 0
        raw = db.get(LedgerBalance, row["id"])
        assert raw is not None and raw.closing == Decimal("-1000")


def test_database_trigger_rejects_fractional_rial_columns(draft_client):
    year_id, _, version_id, row, destination_id = _prepare_source(
        draft_client, code="FRACTIONALRIAL"
    )

    def corrupt_fractional_amount(_mapper, _connection, transfer):
        transfer.amount_rial = 1.5
        transfer.origin_delta_rial = 1.5
        transfer.destination_delta_rial = -1.5

    event.listen(LedgerBalanceTransfer, "before_insert", corrupt_fractional_amount)
    try:
        response = draft_client.post(
            _transfer_path(year_id, version_id, row["id"]),
            json={
                "destination_mapping_entry_id": destination_id,
                "amount_rial": "1",
                "request_key": "fractional-rial-database-guard",
                "reason": "Fractional rial rejection",
                "evidence": "Synthetic database trigger T1",
            },
        )
    finally:
        event.remove(LedgerBalanceTransfer, "before_insert", corrupt_fractional_amount)

    assert response.status_code == 409, response.text
    visible = draft_client.get(_transfer_path(year_id, version_id, row["id"]))
    assert visible.status_code == 200, visible.text
    assert visible.json()["transfers"] == []
    assert visible.json()["remaining_rial"] == "1000"


def test_concurrent_transfers_cannot_spend_the_same_free_balance(draft_client):
    year_id, _, version_id, row, destination_id = _prepare_source(
        draft_client, code="CONCURRENTTRANSFER"
    )
    engine = _engine()
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        user = db.scalar(select(User).where(User.username == "root"))
        assert user is not None
        detached_user = User(id=user.id, username=user.username)

    barrier = Barrier(2)

    def attempt(amount: int, key: str):
        with factory() as db:
            barrier.wait(timeout=10)
            try:
                result = create_partial_transfer(
                    db,
                    year_id=year_id,
                    version_id=version_id,
                    ledger_balance_id=row["id"],
                    destination_mapping_entry_id=destination_id,
                    amount_rial=amount,
                    request_key=key,
                    reason="Concurrent synthetic transfer",
                    evidence="Synthetic concurrent voucher",
                    user=detached_user,
                )
                db.commit()
                return ("accepted", result)
            except PartialTransferError as exc:
                db.rollback()
                return ("rejected", str(exc))

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(attempt, 700, "concurrent-700"),
            pool.submit(attempt, 500, "concurrent-500"),
        ]
        outcomes = [future.result(timeout=60)[0] for future in futures]
    assert sorted(outcomes) == ["accepted", "rejected"]

    with factory() as db:
        transfers = db.scalars(
            select(LedgerBalanceTransfer).where(
                LedgerBalanceTransfer.year_id == year_id,
                LedgerBalanceTransfer.ledger_balance_id == row["id"],
            )
        ).all()
        assert len(transfers) == 1
        assert transfers[0].amount_rial in {500, 700}
        assert sum(item.amount_rial for item in transfers) <= 1000
        raw = db.get(LedgerBalance, row["id"])
        assert raw is not None and raw.closing == Decimal("-1000")


def test_transfer_api_preserves_rial_above_javascript_safe_integer(draft_client):
    year_id, _, version_id, row, destination_id = _prepare_source(
        draft_client, closing="9007199254740990", debit="9007199254740993", credit="3",
        code="EXACTRIAL",
    )
    response = draft_client.post(
        _transfer_path(year_id, version_id, row["id"]),
        json={
            "destination_mapping_entry_id": destination_id,
            "amount_rial": "1",
            "request_key": "exact-rial-one",
            "reason": "Exact integer serialization",
            "evidence": "Synthetic exact-rial voucher",
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["raw_closing_rial"] == "9007199254740990"
    assert result["remaining_rial"] == "9007199254740989"
    allocations = {item["mapping_entry_id"]: item["balance_rial"] for item in result["allocations"]}
    assert allocations[row["mapping_source_entry_id"]] == "9007199254740989"
    assert allocations[destination_id] == "1"


@pytest.mark.parametrize("invalid_amount", [True, 1.0, 1.5])
def test_transfer_api_rejects_boolean_and_float_amounts(draft_client, invalid_amount):
    year_id, _, version_id, row, destination_id = _prepare_source(
        draft_client, code=f"STRICTAMOUNT{str(invalid_amount).replace('.', '')}"
    )
    path = _transfer_path(year_id, version_id, row["id"])
    response = draft_client.post(
        path,
        json={
            "destination_mapping_entry_id": destination_id,
            "amount_rial": invalid_amount,
            "request_key": "strict-amount-rejection",
            "reason": "Strict integer validation",
            "evidence": "Synthetic API T1",
        },
    )
    assert response.status_code == 422, response.text
    visible = draft_client.get(path)
    assert visible.status_code == 200, visible.text
    assert visible.json()["transfers"] == []
    assert visible.json()["remaining_rial"] == "1000"


def test_transfer_api_rejects_boolean_and_float_destination_ids(draft_client):
    year_id, _, version_id, row, destination_id = _prepare_source(
        draft_client, code="STRICTDESTINATION"
    )
    path = _transfer_path(year_id, version_id, row["id"])
    for invalid_id in (True, float(destination_id)):
        response = draft_client.post(
            path,
            json={
                "destination_mapping_entry_id": invalid_id,
                "amount_rial": "1",
                "request_key": f"strict-destination-{invalid_id}",
                "reason": "Strict identifier validation",
                "evidence": "Synthetic API T1",
            },
        )
        assert response.status_code == 422, response.text
    visible = draft_client.get(path)
    assert visible.status_code == 200, visible.text
    assert visible.json()["transfers"] == []
    assert visible.json()["remaining_rial"] == "1000"


def test_destination_search_is_scoped_to_the_confirmed_mapping_version(draft_client):
    year_id, mapping_id, _, _, destination_id = _prepare_source(
        draft_client, code="DESTSEARCH"
    )
    response = draft_client.get(
        f"/api/v1/years/{year_id}/mapping-source/versions/{mapping_id}/entries",
        params={"q": "009999"},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["mapping_version_id"] == mapping_id
    assert [entry["id"] for entry in result["entries"]] == [destination_id]
    assert result["entries"][0]["note_number"] == "13"
