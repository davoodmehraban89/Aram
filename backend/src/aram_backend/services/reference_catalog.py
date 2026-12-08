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
    validate_catalog(data)
    return data


def _tree(items: list[dict[str, Any]], label: str) -> dict[str, dict[str, Any]]:
    by_key = {item["key"]: item for item in items}
    if len(by_key) != len(items) or any(not key for key in by_key):
        raise ValueError(f"duplicate/empty {label} identity")
    for item in items:
        visited = {item["key"]}
        parent = item["parent"]
        while parent is not None:
            if parent not in by_key or parent in visited:
                raise ValueError(f"invalid {label} parent or cycle")
            visited.add(parent)
            parent = by_key[parent]["parent"]
    return by_key


def validate_catalog(data: dict[str, Any]) -> None:
    """Fail closed on malformed packaged data; this does not certify accounting rules."""
    nodes = data["nodes"]
    by_key = _tree(nodes, "reference")
    navigation = _tree(data["navigation"], "navigation")
    for node in [*nodes, *data["navigation"]]:
        if not 1 <= node["source_page"] <= data["source"]["pages"]:
            raise ValueError("invalid reference page")
    for node in nodes:
        if node["assigned_number"] is not None or node["account_target"] is not False:
            raise ValueError("reference catalog cannot assign numbers or mapping targets")
        if node["kind"] not in {"note", "disclosure", "table_component", "table_axis"}:
            raise ValueError("unknown reference kind")
        if (node["parent"] is None) != (node["kind"] == "note"):
            raise ValueError("only note roots may have navigation memberships")
        if node["group"] not in data["groups"]:
            raise ValueError("unknown reference group")
        memberships = node["navigation_keys"]
        if (node["parent"] is None and not memberships) or (
            node["parent"] is not None and memberships
        ):
            raise ValueError("invalid navigation memberships")
        if len(memberships) != len(set(memberships)) or any(
            key not in navigation for key in memberships
        ):
            raise ValueError("unknown/duplicate navigation membership")
        if node["parent"] is not None and by_key[node["parent"]]["group"] != node["group"]:
            raise ValueError("cross-group reference parent")
    counts = {
        "root_headings": "note",
        "named_children": "disclosure",
        "table_components": "table_component",
        "table_axes": "table_axis",
    }
    if any(
        data["coverage"][field] != sum(node["kind"] == kind for node in nodes)
        for field, kind in counts.items()
    ):
        raise ValueError("reference coverage does not match actual nodes")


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
            "kind",
            "source_kind",
            "aggregation",
            "navigation_keys",
            "account_target",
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
                node["kind"],
                node["source_kind"],
                node["aggregation"],
                ",".join(node["navigation_keys"]),
                node["account_target"],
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
    guide.append([data["navigation_warning"]])
    guide.append(
        [
            "table_component/table_axis",
            "جزء یا محور جدول است، نه زیر‌یادداشت شماره‌دار یا مقصد نگاشت. نمای تحلیلی، گردش و مبلغ مانده را با هم جمع نکنید.",
        ]
    )
    nav = wb.create_sheet("Navigation")
    nav.append(["key", "parent_key", "title", "source_page"])
    for entry in data["navigation"]:
        nav.append([entry["key"], entry["parent"], entry["title"], entry["source_page"]])
    guide.append(["source_sha256", data["source"]["sha256"]])
    for sheet in wb:
        sheet.freeze_panes = "A2"
        sheet.sheet_view.rightToLeft = True
    stream = BytesIO()
    wb.save(stream)
    wb.close()
    return stream.getvalue()
