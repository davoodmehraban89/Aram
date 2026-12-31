"""Independent fresh-checkout T1 for persisted partial-transfer behavior.

Uses only synthetic workbooks and a temporary SQLite database. Exercises the
authenticated API, exact-rial serialization, atomic two-sided persistence,
idempotency, scope/overdraw guards, audit-chain integrity, and raw-ledger
immutability without touching customer or canonical workbook data.
"""

from __future__ import annotations

import hashlib
import tempfile
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session, sessionmaker

from aram_backend.config import Settings
from aram_backend.database import Base, build_engine, ensure_triggers, get_session
from aram_backend.main import app
from aram_backend.models import AuditEntry, LedgerBalance, LedgerBalanceTransfer, MappingSourceEntry
from aram_backend.services.audit import verify_chain
from aram_backend.source_1404_rows import SOURCE_HEADERS

CREDENTIAL = "fixture-transfer-value"
MAPPING_HEADERS = (
    "کد حساب", "T1_CODE", "جاری / سرمایه ای", "T4_CODE", "T4_NAME", "نوع",
    "کد يادداشت", "شرح يادداشت", "شرح يادداشت فرعی", "فرمول جاری عمرانی",
    "فرمول یادداشت اصلی", "فرمول یادداشت فرعی",
) + tuple(f"unused_{index}" for index in range(6))


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def _mapping_bytes() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    sheet.append(MAPPING_HEADERS)
    sheet.append((
        "008161", "01", "جاری", "004", "تفصیل چهار", "O", "12",
        "عنوان یادداشت", "شرح فرعی", "1101O", "1101O6", "1101O6A",
        None, None, None, None, None, None,
    ))
    sheet.append((
        "009999", "02", "جاری", "005", "تفصیل مقصد", "O", "13",
        "یادداشت مقصد", "شرح فرعی مقصد", "1101O", "1101O6", "1101O6A",
        None, None, None, None, None, None,
    ))
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    return stream.getvalue()


def _source_bytes(*, opening: str = "0", debit: str = "0",
                  credit: str = "1000", closing: str = "-1000") -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Source"
    sheet.append([None] * 19 + ["=SUM(T3:T4)"])
    sheet.append(SOURCE_HEADERS)
    sheet.append((
        "10", "عنوان یادداشت", "شرح فرعی", "جاری", "008161", "o", 1404,
        "07", "کل آزمایشی", "001", "حساب آزمایشی", "01", "تفصیل اول",
        "002", "تفصیل دوم", "03", "تفصیل سوم", "004", "تفصیل چهارم",
        opening, debit, credit, closing, closing, "طبقه", closing,
    ))
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    return stream.getvalue()


def _create_year_and_mapping(
    client: TestClient, *, code: str, headers: dict[str, str]
) -> tuple[int, int]:
    company = client.post(
        "/api/v1/companies",
        json={"code": code, "name": "Synthetic transfer T1", "year": 1404},
        headers=headers,
    )
    assert company.status_code == 200, company.text
    year_id = company.json()["year_id"]
    content = _mapping_bytes()
    media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    preview = client.post(
        f"/api/v1/years/{year_id}/mapping-source/preview",
        files={"file": ("mapping_1404.xlsx", content, media)},
        headers=headers,
    )
    assert preview.status_code == 200, preview.text
    preview_data = preview.json()
    confirmed = client.post(
        f"/api/v1/years/{year_id}/mapping-source/confirm",
        data={
            "preview_id": preview_data["preview_id"],
            "file_sha256": preview_data["file_sha256"],
            "request_key": f"{code.lower()}-mapping-confirm",
        },
        files={"file": ("mapping_1404.xlsx", content, media)},
        headers=headers,
    )
    assert confirmed.status_code == 200, confirmed.text
    return year_id, confirmed.json()["mapping_version_id"]


def _confirm_ledger(
    client: TestClient, *, year_id: int, mapping_version_id: int,
    headers: dict[str, str],
) -> tuple[int, dict[str, object]]:
    content = _source_bytes()
    media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    preview = client.post(
        f"/api/v1/years/{year_id}/ledger-source/preview",
        data={"mapping_version_id": str(mapping_version_id)},
        files={"file": ("source_1404.xlsx", content, media)},
        headers=headers,
    )
    assert preview.status_code == 200, preview.text
    preview_data = preview.json()
    assert preview_data["can_confirm"] is True
    assert preview_data["mapping_counts"]["matched"] == 1
    confirmed = client.post(
        f"/api/v1/years/{year_id}/ledger-source/confirm",
        data={
            "preview_id": preview_data["preview_id"],
            "file_sha256": preview_data["file_sha256"],
            "mapping_version_id": str(mapping_version_id),
            "request_key": f"ledger-confirm-{year_id}",
            "acknowledge_warnings": "false",
        },
        files={"file": ("source_1404.xlsx", content, media)},
        headers=headers,
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["file_sha256"] == hashlib.sha256(content).hexdigest()
    version_id = confirmed.json()["ledger_source_version_id"]
    rows = client.get(
        f"/api/v1/years/{year_id}/ledger-source/versions/{version_id}/rows",
        params={"status": "matched", "limit": 10},
        headers=headers,
    )
    assert rows.status_code == 200, rows.text
    [row] = rows.json()["rows"]
    assert row["closing"] == "-1000"
    return version_id, row


def _count_transfers(session: Session, year_id: int) -> int:
    return int(session.scalar(
        select(func.count()).select_from(LedgerBalanceTransfer).where(
            LedgerBalanceTransfer.year_id == year_id
        )
    ) or 0)


def _run() -> None:
    with tempfile.TemporaryDirectory(prefix="aram-transfer-t1-") as directory:
        root = Path(directory)
        engine = build_engine(f"sqlite:///{root / 'transfer-t1.sqlite'}")
        Base.metadata.create_all(engine)
        ensure_triggers(engine)
        factory = sessionmaker(bind=engine, expire_on_commit=False)

        def override_session():
            with factory() as session:
                yield session

        app.dependency_overrides[get_session] = override_session
        settings = Settings(source_store_root=str(root / "store"))
        try:
            with (
                patch("aram_backend.statement_api.get_settings", return_value=settings),
                patch("aram_backend.admin_api.get_settings", return_value=settings),
                TestClient(app) as client,
            ):
                bootstrap = client.post(
                    "/api/v1/users",
                    json={"username": "t1-root", "password": CREDENTIAL},
                )
                assert bootstrap.status_code == 200, bootstrap.text
                admin = _login(client, "t1-root", CREDENTIAL)

                year_id, mapping_version_id = _create_year_and_mapping(
                    client, code="TRANSFER-T1", headers=admin
                )
                version_id, row = _confirm_ledger(
                    client, year_id=year_id, mapping_version_id=mapping_version_id,
                    headers=admin,
                )
                origin_id = row["mapping_source_entry_id"]
                destination_page = client.get(
                    f"/api/v1/years/{year_id}/mapping-source/versions/{mapping_version_id}/entries",
                    params={"q": "009999", "limit": 10},
                    headers=admin,
                )
                assert destination_page.status_code == 200, destination_page.text
                [destination] = destination_page.json()["entries"]
                destination_id = destination["id"]
                assert destination_id != origin_id

                path = (
                    f"/api/v1/years/{year_id}/ledger-source/versions/{version_id}"
                    f"/rows/{row['id']}/transfers"
                )
                request = {
                    "destination_mapping_entry_id": destination_id,
                    "amount_rial": "300",
                    "request_key": "transfer-t1-300",
                    "reason": "Synthetic allocation correction",
                    "evidence": "Synthetic voucher T1",
                }
                created = client.post(path, json=request, headers=admin)
                assert created.status_code == 200, created.text
                result = created.json()
                assert result["replayed"] is False
                assert result["amount_rial"] == "300"
                assert result["origin_delta_rial"] == "300"
                assert result["destination_delta_rial"] == "-300"
                assert result["raw_closing_rial"] == "-1000"
                assert result["remaining_rial"] == "700"
                allocations = {
                    item["mapping_entry_id"]: item["balance_rial"]
                    for item in result["allocations"]
                }
                assert allocations == {origin_id: "-700", destination_id: "-300"}

                replay = client.post(path, json=request, headers=admin)
                assert replay.status_code == 200, replay.text
                assert replay.json()["replayed"] is True
                assert replay.json()["transfer_id"] == result["transfer_id"]

                conflict = client.post(
                    path, json={**request, "amount_rial": "301"}, headers=admin
                )
                assert conflict.status_code == 409, conflict.text
                overdraw = client.post(
                    path,
                    json={**request, "request_key": "transfer-t1-overdraw", "amount_rial": "701"},
                    headers=admin,
                )
                assert overdraw.status_code == 422, overdraw.text

                for invalid_amount in (True, 1.0, 1.5):
                    invalid = client.post(
                        path,
                        json={**request, "request_key": f"invalid-amount-{invalid_amount}",
                              "amount_rial": invalid_amount},
                        headers=admin,
                    )
                    assert invalid.status_code == 422, invalid.text

                for invalid_destination in (True, float(destination_id)):
                    invalid = client.post(
                        path,
                        json={**request, "request_key": f"invalid-destination-{invalid_destination}",
                              "destination_mapping_entry_id": invalid_destination},
                        headers=admin,
                    )
                    assert invalid.status_code == 422, invalid.text

                other_year, other_mapping = _create_year_and_mapping(
                    client, code="TRANSFER-FOREIGN", headers=admin
                )
                foreign_page = client.get(
                    f"/api/v1/years/{other_year}/mapping-source/versions/{other_mapping}/entries",
                    params={"q": "009999", "limit": 10},
                    headers=admin,
                )
                assert foreign_page.status_code == 200, foreign_page.text
                [foreign_destination] = foreign_page.json()["entries"]
                foreign = client.post(
                    path,
                    json={**request, "request_key": "transfer-t1-foreign",
                          "destination_mapping_entry_id": foreign_destination["id"]},
                    headers=admin,
                )
                assert foreign.status_code == 422, foreign.text

                def corrupt_pair(_mapper, _connection, transfer):
                    transfer.destination_delta_rial = transfer.origin_delta_rial

                event.listen(LedgerBalanceTransfer, "before_insert", corrupt_pair)
                try:
                    atomic_failure = client.post(
                        path,
                        json={**request, "request_key": "transfer-t1-atomic-failure",
                              "amount_rial": "1"},
                        headers=admin,
                    )
                finally:
                    event.remove(LedgerBalanceTransfer, "before_insert", corrupt_pair)
                assert atomic_failure.status_code == 409, atomic_failure.text

                def corrupt_fractional_amount(_mapper, _connection, transfer):
                    transfer.amount_rial = 1.5
                    transfer.origin_delta_rial = 1.5
                    transfer.destination_delta_rial = -1.5

                event.listen(
                    LedgerBalanceTransfer, "before_insert", corrupt_fractional_amount
                )
                try:
                    fractional_failure = client.post(
                        path,
                        json={
                            **request,
                            "request_key": "transfer-t1-fractional-rial",
                            "amount_rial": "1",
                        },
                        headers=admin,
                    )
                finally:
                    event.remove(
                        LedgerBalanceTransfer, "before_insert", corrupt_fractional_amount
                    )
                assert fractional_failure.status_code == 409, fractional_failure.text

                visible = client.get(path, headers=admin)
                assert visible.status_code == 200, visible.text
                assert visible.json()["remaining_rial"] == "700"
                assert len(visible.json()["transfers"]) == 1

                with factory() as db:
                    raw = db.get(LedgerBalance, row["id"])
                    assert raw is not None and raw.closing == Decimal("-1000")
                    record = db.scalar(
                        select(LedgerBalanceTransfer).where(
                            LedgerBalanceTransfer.year_id == year_id,
                            LedgerBalanceTransfer.ledger_balance_id == row["id"],
                        )
                    )
                    assert record is not None
                    assert record.amount_rial == 300
                    assert record.origin_delta_rial == 300
                    assert record.destination_delta_rial == -300
                    assert record.reason == request["reason"]
                    assert record.evidence == request["evidence"]
                    assert _count_transfers(db, year_id) == 1
                    assert verify_chain(db)
                    audit = db.scalar(
                        select(AuditEntry).where(
                            AuditEntry.action == "ledger_balance.partial_transfer",
                            AuditEntry.year_id == year_id,
                        )
                    )
                    assert audit is not None
                    assert audit.payload_json["transfer_id"] == record.id
                print(
                    "PASS: independent persisted-transfer T1; exact 300/700 signed allocations; "
                    "idempotent replay; conflict/overdraw/cross-year/strict-type rejection; "
                    "atomic pair and fractional-rial rollback; audit-chain integrity; raw ledger unchanged"
                )
        finally:
            app.dependency_overrides.clear()
            Base.metadata.drop_all(engine)
            engine.dispose()


def main() -> None:
    _run()


if __name__ == "__main__":
    main()
