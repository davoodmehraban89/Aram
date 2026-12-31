from __future__ import annotations

import hashlib
from io import BytesIO

from openpyxl import Workbook

from aram_backend.source_1404_rows import SOURCE_HEADERS

pytest_plugins = ("test_workspace_api",)


MAPPING_HEADERS = (
    "کد حساب", "T1_CODE", "جاری / سرمایه ای", "T4_CODE", "T4_NAME", "نوع",
    "کد يادداشت", "شرح يادداشت", "شرح يادداشت فرعی", "فرمول جاری عمرانی",
    "فرمول یادداشت اصلی", "فرمول یادداشت فرعی",
) + tuple(f"unused_{index}" for index in range(6))


def mapping_bytes() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    sheet.append(MAPPING_HEADERS)
    sheet.append(
        (
            "008161", "01", "جاری", "004", "تفصیل چهار", "O", "12",
            "عنوان یادداشت", "شرح فرعی", "1101O", "1101O6", "1101O6A",
            None, None, None, None, None, None,
        )
    )
    sheet.append(
        (
            "009999", "02", "جاری", "005", "تفصیل مقصد", "O", "13",
            "یادداشت مقصد", "شرح فرعی مقصد", "1101O", "1101O6", "1101O6A",
            None, None, None, None, None, None,
        )
    )
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    return stream.getvalue()


def source_bytes(
    *,
    opening: str = "0",
    debit: str = "9007199254740993",
    credit: str = "3",
    closing: str = "9007199254740990",
) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Source"
    sheet.append([None] * 19 + ["=SUM(T3:T4)"])
    sheet.append(SOURCE_HEADERS)
    sheet.append(
        (
            "10", "عنوان یادداشت", "شرح فرعی", "جاری", "008161", "o", 1404,
            "07", "کل آزمایشی", "001", "حساب آزمایشی", "01", "تفصیل اول",
            "002", "تفصیل دوم", "03", "تفصیل سوم", "004", "تفصیل چهارم",
            opening, debit, credit, closing,
            closing, "طبقه", closing,
        )
    )
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    return stream.getvalue()


def create_year(client, code: str = "LEDGERAPI") -> int:
    response = client.post(
        "/api/v1/companies",
        json={"code": code, "name": "Ledger API Test", "year": 1404},
    )
    assert response.status_code == 200, response.text
    return response.json()["year_id"]


def create_mapping_version(client, year_id: int) -> int:
    content = mapping_bytes()
    preview = client.post(
        f"/api/v1/years/{year_id}/mapping-source/preview",
        files={"file": ("mapping_1404.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert preview.status_code == 200, preview.text
    payload = preview.json()
    confirmed = client.post(
        f"/api/v1/years/{year_id}/mapping-source/confirm",
        data={
            "preview_id": payload["preview_id"],
            "file_sha256": payload["file_sha256"],
            "request_key": "ledger-api-mapping",
        },
        files={"file": ("mapping_1404.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert confirmed.status_code == 200, confirmed.text
    return confirmed.json()["mapping_version_id"]


def test_normal_api_previews_and_imports_exact_original_1404_workbook(draft_client):
    year_id = create_year(draft_client)
    mapping_version_id = create_mapping_version(draft_client, year_id)
    content = source_bytes()
    file = ("source_1404.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    preview = draft_client.post(
        f"/api/v1/years/{year_id}/ledger-source/preview",
        data={"mapping_version_id": str(mapping_version_id)},
        files={"file": file},
    )
    assert preview.status_code == 200, preview.text
    payload = preview.json()
    assert payload["file_sha256"] == hashlib.sha256(content).hexdigest()
    assert payload["can_confirm"] is True
    assert payload["importable_row_count"] == 1
    assert payload["mapping_counts"]["matched"] == 1
    assert payload["requires_acknowledgement"] is False
    assert payload["formula_cell_count"] == 0
    assert payload["formula_samples"] == []
    assert payload["sample_rows"][0]["amounts"]["Debit"] == "9007199254740993"

    confirmed = draft_client.post(
        f"/api/v1/years/{year_id}/ledger-source/confirm",
        data={
            "preview_id": payload["preview_id"],
            "file_sha256": payload["file_sha256"],
            "mapping_version_id": str(mapping_version_id),
            "request_key": "ledger-api-confirm",
            "acknowledge_warnings": "false",
        },
        files={"file": file},
    )
    assert confirmed.status_code == 200, confirmed.text
    receipt = confirmed.json()
    assert receipt["version"] == 1
    assert receipt["row_count"] == 1
    assert receipt["mapping_counts"]["matched"] == 1
    assert receipt["formula_cell_count"] == 0
    assert receipt["replayed"] is False

    from aram_backend.config import get_settings
    from aram_backend.services.source_store import SourceStore

    assert SourceStore(get_settings().source_store_root).get(receipt["file_sha256"]) == content
    versions = draft_client.get(
        f"/api/v1/years/{year_id}/ledger-source/versions"
    )
    assert versions.status_code == 200, versions.text
    assert [item["version"] for item in versions.json()] == [1]
    path = f"/api/v1/years/{year_id}/ledger-source/versions/{receipt['ledger_source_version_id']}/rows"
    page = draft_client.get(path, params={"account": "008161", "limit": 1, "status": "matched"})
    assert page.status_code == 200, page.text
    assert page.json()["total"] == 1
    [visible] = page.json()["rows"]
    assert visible["source_row"] == 3
    assert visible["debit"] == "9007199254740993"
    assert visible["candidates"][0]["subnote_title"] == "شرح فرعی"
    assert draft_client.get(path, params={"status": "ambiguous"}).json()["rows"] == []
    assert draft_client.get(path, params={"offset": 1}).json()["rows"] == []
    assert draft_client.get(path, params={"limit": 201}).status_code == 422
    replay = draft_client.post(
        f"/api/v1/years/{year_id}/ledger-source/confirm",
        data={
            "preview_id": payload["preview_id"],
            "file_sha256": payload["file_sha256"],
            "mapping_version_id": str(mapping_version_id),
            "request_key": "ledger-api-confirm",
            "acknowledge_warnings": "false",
        },
        files={"file": file},
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["replayed"] is True
    assert replay.json()["receipt_id"] == receipt["receipt_id"]
    assert len(draft_client.get(f"/api/v1/years/{year_id}/ledger-source/versions").json()) == 1


def test_normal_api_rejects_changed_file_after_preview(draft_client):
    year_id = create_year(draft_client)
    mapping_version_id = create_mapping_version(draft_client, year_id)
    content = source_bytes()
    preview = draft_client.post(
        f"/api/v1/years/{year_id}/ledger-source/preview",
        data={"mapping_version_id": str(mapping_version_id)},
        files={"file": ("source_1404.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert preview.status_code == 200, preview.text
    payload = preview.json()
    changed = content + b"changed"
    confirmed = draft_client.post(
        f"/api/v1/years/{year_id}/ledger-source/confirm",
        data={
            "preview_id": payload["preview_id"],
            "file_sha256": payload["file_sha256"],
            "mapping_version_id": str(mapping_version_id),
            "request_key": "ledger-api-changed",
            "acknowledge_warnings": "false",
        },
        files={"file": ("source_1404.xlsx", changed, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert confirmed.status_code == 409
