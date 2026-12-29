from __future__ import annotations

import hashlib
from io import BytesIO

pytest_plugins = ("test_workspace_api",)

HEADERS = (
    "کد حساب", "T1_CODE", "جاری / سرمایه ای", "T4_CODE", "T4_NAME", "نوع",
    "کد يادداشت", "شرح يادداشت", "شرح يادداشت فرعی", "فرمول جاری عمرانی",
    "فرمول یادداشت اصلی", "فرمول یادداشت فرعی",
) + tuple(f"unused_{index}" for index in range(6))


def mapping_bytes(account_code: str = "8161") -> bytes:
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    sheet.append(HEADERS)
    sheet.append(
        (
            account_code,
            "001",
            "",
            "004",
            "تفصیل چهار",
            "OE",
            "10",
            "عنوان یادداشت",
            "شرح فرعی",
            "1101O",
            "1101O6",
            "1101O6A",
            None,
            None,
            None,
            None,
            None,
            None,
        )
    )
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    return stream.getvalue()


def create_year(client) -> int:
    response = client.post(
        "/api/v1/companies",
        json={"code": "MAPSRC", "name": "Mapping Source Test", "year": 1404},
    )
    assert response.status_code == 200, response.text
    return response.json()["year_id"]


def preview(client, year_id: int, content: bytes):
    return client.post(
        f"/api/v1/years/{year_id}/mapping-source/preview",
        files={
            "file": (
                "mapping_1404.xlsx",
                content,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )


def confirm(client, year_id: int, content: bytes, preview_json: dict, request_key: str):
    return client.post(
        f"/api/v1/years/{year_id}/mapping-source/confirm",
        data={
            "preview_id": preview_json["preview_id"],
            "file_sha256": preview_json["file_sha256"],
            "request_key": request_key,
        },
        files={
            "file": (
                "mapping_1404.xlsx",
                content,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )


def test_mapping_preview_is_available_before_any_ledger_is_imported(draft_client):
    year_id = create_year(draft_client)
    content = mapping_bytes()
    response = preview(draft_client, year_id, content)

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["sheet_name"] == "Data"
    assert payload["source_row_count"] == 1
    assert payload["source_column_count"] == 18
    assert payload["file_sha256"] == hashlib.sha256(content).hexdigest()
    assert payload["can_confirm"] is True
    assert draft_client.get(
        f"/api/v1/years/{year_id}/mapping-source/versions"
    ).json() == []


def test_preview_accepts_a_renamed_valid_mapping_workbook(draft_client):
    year_id = create_year(draft_client)
    response = draft_client.post(
        f"/api/v1/years/{year_id}/mapping-source/preview",
        files={
            "file": (
                "mapping_copy.xlsx",
                mapping_bytes(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["can_confirm"] is True
    assert response.json()["filename"] == "mapping_copy.xlsx"


def test_confirm_is_bound_to_exact_preview_file_and_idempotency_key(draft_client):
    year_id = create_year(draft_client)
    content = mapping_bytes()
    first_preview = preview(draft_client, year_id, content).json()

    first = confirm(draft_client, year_id, content, first_preview, "mapping-request-1")
    assert first.status_code == 200, first.text
    first_receipt = first.json()
    assert first_receipt["version"] == 1
    assert first_receipt["replayed"] is False

    from aram_backend.config import get_settings
    from aram_backend.services.source_store import SourceStore

    stored = SourceStore(get_settings().source_store_root).get(first_receipt["file_sha256"])
    assert stored == content

    replay = confirm(draft_client, year_id, content, first_preview, "mapping-request-1")
    assert replay.status_code == 200, replay.text
    assert replay.json()["mapping_version_id"] == first_receipt["mapping_version_id"]
    assert replay.json()["replayed"] is True

    second_preview = preview(draft_client, year_id, content).json()
    wrong_preview_replay = confirm(
        draft_client, year_id, content, second_preview, "mapping-request-1"
    )
    assert wrong_preview_replay.status_code == 409

    changed_file = mapping_bytes("8491")
    changed_replay = confirm(
        draft_client, year_id, changed_file, first_preview, "mapping-request-1"
    )
    assert changed_replay.status_code == 409

    changed_preview = preview(draft_client, year_id, changed_file).json()
    second_version = confirm(
        draft_client, year_id, changed_file, changed_preview, "mapping-request-2"
    )
    assert second_version.status_code == 200, second_version.text
    assert second_version.json()["version"] == 2

    versions = draft_client.get(
        f"/api/v1/years/{year_id}/mapping-source/versions"
    ).json()
    assert [item["version"] for item in versions] == [2, 1]


def test_preview_reports_exact_row_and_column_and_blocks_bad_confirmation(draft_client):
    from openpyxl import Workbook

    year_id = create_year(draft_client)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    sheet.append(HEADERS)
    sheet.append(
        (
            None,
            "001",
            "",
            "004",
            "تفصیل چهار",
            "OE",
            "10",
            "عنوان یادداشت",
            "شرح فرعی",
            "1101O",
            "1101O6",
            "1101O6A",
            None,
            None,
            None,
            None,
            None,
            None,
        )
    )
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    content = stream.getvalue()

    response = preview(draft_client, year_id, content)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["can_confirm"] is False
    assert payload["issues"][0]["sheet"] == "Data"
    assert payload["issues"][0]["row"] == 2
    assert payload["issues"][0]["column"] == "A"

    rejected = confirm(draft_client, year_id, content, payload, "bad-mapping")
    assert rejected.status_code == 409


def test_empty_preview_cannot_be_confirmed_through_direct_api(draft_client):
    from openpyxl import Workbook

    year_id = create_year(draft_client)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    sheet.append(HEADERS)
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    content = stream.getvalue()

    result = preview(draft_client, year_id, content)
    assert result.status_code == 200, result.text
    payload = result.json()
    assert payload["source_row_count"] == 0
    assert payload["can_confirm"] is False
    rejected = confirm(draft_client, year_id, content, payload, "empty-mapping")
    assert rejected.status_code == 409, rejected.text
    assert draft_client.get(f"/api/v1/years/{year_id}/mapping-source/versions").json() == []


def test_real_1404_workbook_can_be_confirmed_without_conversion(draft_client):
    from pathlib import Path

    from aram_backend.config import get_settings
    from aram_backend.services.source_store import SourceStore

    year_id = create_year(draft_client)
    root = Path(__file__).resolve().parents[2]
    content = (root / "data/mappings/mapping_1404.xlsx").read_bytes()
    result = preview(draft_client, year_id, content)
    assert result.status_code == 200, result.text
    payload = result.json()
    assert payload["source_row_count"] == 497
    assert [(issue["row"], issue["column"], issue["blocking"]) for issue in payload["issues"]] == [
        (row, "I", False) for row in (175, 200, 288, 294, 307, 340, 429)
    ]
    assert payload["can_confirm"] is True, payload["issues"]
    confirmed = confirm(draft_client, year_id, content, payload, "real-1404-mapping")
    assert confirmed.status_code == 200, confirmed.text
    receipt = confirmed.json()
    assert receipt["row_count"] == 497
    assert SourceStore(get_settings().source_store_root).get(receipt["file_sha256"]) == content
