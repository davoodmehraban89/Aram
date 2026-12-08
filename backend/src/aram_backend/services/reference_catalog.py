"""Offline, read-only reference topics; never a financial mapping rule."""

from __future__ import annotations

import json
import sys
from io import BytesIO
from pathlib import Path
from typing import Any

from openpyxl import Workbook


def reference_catalog() -> dict[str, Any]:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[4]))
    data: dict[str, Any] = json.loads(
        (root / "packs/reference-audit-1405/catalog.json").read_text(encoding="utf-8")
    )
    nodes = data["nodes"]
    by_key = {node["key"]: node for node in nodes}
    if len(by_key) != len(nodes):
        raise ValueError("duplicate reference identity")
    for node in nodes:
        if node["assigned_number"] is not None:
            raise ValueError("reference catalog cannot assign year numbers")
        if node["parent"] is not None:
            parent = by_key.get(node["parent"])
            if parent is None or parent["parent"] is not None:
                raise ValueError("invalid reference parent")
        if not 1 <= node["source_page"] <= data["source"]["pages"]:
            raise ValueError("invalid reference page")
    return data


def reference_workbook() -> bytes:
    data = reference_catalog()
    wb = Workbook()
    ws = wb.active
    ws.title = "ReferenceTopics"
    ws.append(
        [
            "catalog_id",
            "topic_key",
            "parent_key",
            "title",
            "navigation_group",
            "assigned_number",
            "source_page",
            "source_label",
        ]
    )
    for node in data["nodes"]:
        ws.append(
            [
                data["catalog_id"],
                node["key"],
                node["parent"],
                node["title"],
                data["groups"][node["group"]],
                None,
                node["source_page"],
                node["source_label"],
            ]
        )
    guide = wb.create_sheet("Guide")
    guide.append([data["title"], data["profile"]])
    guide.append([data["warning"]])
    guide.append(
        [
            "این خروجی فقط فهرست مرجع است؛ ورودی قالب قدیمی نگاشت نیست و تغییر آن هنوز در برنامه اعمال نمی‌شود."
        ]
    )
    guide.append(
        [
            "assigned_number عمداً خالی است؛ source_label فقط نشانی بند در منبع است، نه شماره دوره شما."
        ]
    )
    guide.append(
        ["کلید موضوع و والد مستقل از شماره‌اند؛ تغییر شماره نباید مقصد حساب یا فرمول را تغییر دهد."]
    )
    guide.append(["source_sha256", data["source"]["sha256"]])
    for sheet in wb:
        sheet.freeze_panes = "A2"
        sheet.sheet_view.rightToLeft = True
    stream = BytesIO()
    wb.save(stream)
    wb.close()
    return stream.getvalue()
