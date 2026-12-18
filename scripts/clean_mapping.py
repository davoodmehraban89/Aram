"""WO-A Task A: deterministic evidence, never updates an existing source file.

Run with Python + openpyxl. Scratch CSV caches are content-hash keyed. Ledger
amounts come directly from XLSX XML decimal strings, not binary float conversions.
Policy account constants live in the supplied pack only. No financial inference.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from openpyxl import load_workbook

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
FIELDS = [
    "account_code",
    "entry_type",
    "cap_class",
    "t1_code",
    "t4_code",
    "note_number",
    "subnote_code",
    "note_title",
    "subnote_title",
    "note_status",
    "paired_with",
    "source_row",
    "note_raw",
]
TRANSLATE = str.maketrans("يك۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "یک01234567890123456789")


def text(value):
    return "" if value is None else str(value)


def key(value):
    return text(value).translate(TRANSLATE).strip()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def protected(root):
    return {
        str(p.relative_to(root)): digest(p)
        for directory in ("data", "samples")
        for p in sorted((root / directory).rglob("*"))
        if p.is_file()
    }


def ledger_cache(path, scratch):
    """Read header with streaming openpyxl; stream raw XML cells once to CSV."""
    cached = scratch / (path.stem + "-" + digest(path) + ".csv")
    if cached.exists():
        return cached
    book = load_workbook(path, read_only=True, data_only=True)
    header = next(book["Source"].iter_rows(min_row=2, max_row=2, values_only=True))
    book.close()
    selected = [
        "year",
        "حساب",
        "نوع",
        "T1_CODE",
        "T2_CODE",
        "T3_CODE",
        "T4_CODE",
        "T5_CODE",
        "جاری / سرمایه ای",
        "OPENING",
        "Debit",
        "Credit",
        "CLOSING",
    ]
    columns = {
        index + 1: selected.index(name)
        for index, name in enumerate(header)
        if name in selected
    }
    temporary = cached.with_suffix(".tmp")
    with (
        ZipFile(path) as archive,
        temporary.open("w", encoding="utf-8", newline="") as out,
    ):
        shared = []
        if "xl/sharedStrings.xml" in archive.namelist():
            with archive.open("xl/sharedStrings.xml") as source:
                for _, node in ET.iterparse(source, events=("end",)):
                    if node.tag == NS + "si":
                        shared.append(
                            "".join(t.text or "" for t in node.iter(NS + "t"))
                        )
                        node.clear()
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["source_row"] + selected)
        with archive.open("xl/worksheets/sheet1.xml") as source:
            for _, node in ET.iterparse(source, events=("end",)):
                if node.tag != NS + "row":
                    continue
                number = int(node.attrib["r"])
                if number > 2:
                    values = [""] * len(selected)
                    for cell in node:
                        column = 0
                        for char in cell.attrib.get("r", ""):
                            if not char.isalpha():
                                break
                            column = column * 26 + ord(char.upper()) - 64
                        if column not in columns:
                            continue
                        raw = cell.findtext(NS + "v", "")
                        if cell.attrib.get("t") == "s":
                            raw = shared[int(raw)] if raw else ""
                        elif cell.attrib.get("t") == "inlineStr":
                            raw = "".join(t.text or "" for t in cell.iter(NS + "t"))
                        values[columns[column]] = raw
                    if any(values):
                        writer.writerow([number] + values)
                node.clear()
    temporary.replace(cached)
    return cached


def run(root, scratch):
    scratch.mkdir(parents=True, exist_ok=True)
    manifest = scratch / "hashes-before.json"
    baseline = (
        json.loads(manifest.read_text()) if manifest.exists() else protected(root)
    )
    assert all(protected(root).get(p) == h for p, h in baseline.items()), (
        "Protected input changed before run"
    )
    manifest.write_text(json.dumps(baseline, indent=2) + "\n")
    policy = json.loads((root / "packs/mapping_cleanup_policy.json").read_text())
    path = root / "data/mappings/mapping_1404.xlsx"
    book = load_workbook(path, read_only=True, data_only=False)
    sheet = book["Data"]
    dimension = [sheet.max_row, sheet.max_column]
    records = []
    formulas = 0
    for number, row in enumerate(sheet.iter_rows(values_only=False), 1):
        formulas += sum(cell.data_type == "f" for cell in row)
        values = [cell.value for cell in row[:12]]
        if number > 1 and any(v is not None for v in values):
            records.append((number, values))
    book.close()
    totals = {}
    detail = {}
    facts = {}
    rows_by_ledger = {}
    for path in sorted((root / "data/source_ledgers").glob("*.xlsx")):
        aggregate = defaultdict(Decimal)
        detailed = defaultdict(Decimal)
        repeated = Counter()
        deltas = []
        count = 0
        nonzero = 0
        with ledger_cache(path, scratch).open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                year, account, kind = (
                    key(row["year"]),
                    key(row["حساب"]),
                    key(row["نوع"]).upper(),
                )
                if not year or not account:
                    raise ValueError(
                        f"Unclassifiable source row in {path.name}: {row['source_row']}"
                    )
                amounts = [
                    Decimal(row[c] or "0")
                    for c in ("OPENING", "Debit", "Credit", "CLOSING")
                ]
                opening, debit, credit, closing = amounts
                aggregate[year, account, kind] += closing
                detailed[
                    year,
                    account,
                    kind,
                    key(row["T1_CODE"]),
                    key(row["T4_CODE"]),
                    key(row["جاری / سرمایه ای"]),
                ] += closing
                repeated[
                    (
                        year,
                        account,
                        *(key(row[f"T{i}_CODE"]) for i in range(1, 5)),
                        kind,
                    )
                ] += 1
                delta = opening + debit - credit - closing
                if delta:
                    deltas.append(
                        {
                            "row": row["source_row"],
                            "year": year,
                            "account": account,
                            "delta": str(delta),
                        }
                    )
                nonzero += any(amounts)
                count += 1
        totals[path.name] = aggregate
        detail[path.name] = detailed
        rows_by_ledger[path.name] = (count, nonzero)
        facts[path.name] = {
            "rows": count,
            "nonzero_movement_rows": nonzero,
            "years": sorted({k[0] for k in aggregate}),
            "account_type_keys": len(aggregate),
            "duplicate_key_groups": sum(v > 1 for v in repeated.values()),
            "max_group": max(repeated.values()),
            "closing_total": str(sum(aggregate.values())),
            "closing_by_year": {
                y: str(sum(v for k, v in aggregate.items() if k[0] == y))
                for y in sorted({k[0] for k in aggregate})
            },
            "identity_delta_rows": deltas,
            "absolute_delta": str(sum(abs(Decimal(d["delta"])) for d in deltas)),
        }
    proved_pairs = {}
    for pair in policy["paired_zero_net"]:
        proven = all(
            all(
                sum(v for (y, a, _), v in values.items() if y == year and a in pair)
                == 0
                for year in {k[0] for k in values}
            )
            and all(any(k[1] == a for k in values) for a in pair)
            for values in totals.values()
        )
        if proven:
            proved_pairs.update({a: next(b for b in pair if b != a) for a in pair})
    output = []
    for number, v in records:
        account, kind, note = key(v[0]), key(v[5]).upper(), key(v[6])
        status = (
            "EquityOnly"
            if account in policy["equity_only"]
            else "ExcludedSystem"
            if account in policy["excluded_system"]
            else "Mapped"
            if note not in policy["placeholder_notes"]
            else "NoNote_PairedZeroNet"
            if account in proved_pairs
            else "Unresolved"
        )
        output.append(
            dict(
                zip(
                    FIELDS,
                    [
                        account,
                        kind,
                        key(v[2]),
                        key(v[1]),
                        key(v[3]),
                        note,
                        "",
                        text(v[7]),
                        text(v[8]),
                        status,
                        proved_pairs.get(account, "")
                        if status == "NoNote_PairedZeroNet"
                        else "",
                        str(number),
                        text(v[6]),
                    ],
                )
            )
        )
    target = root / "data/mappings/mapping_1404_clean.csv"
    with target.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(output)
    counts = Counter(r["note_status"] for r in output)
    lines = [
        "# WO-A Task A — mapping cleanup",
        "",
        "ready for review",
        "",
        "## Re-derived facts and deviations",
        f"- Mapping stored dimensions: {dimension}; nonblank data rows: {len(records)}; meaningful columns: 12; actual formulas: {formulas}.",
        "- subnote_code is empty: source provides a subnote title and text formula key, not an authoritative subnote code. No code inferred.",
        "- cap_class retains normalized source classification; no inferred Current/Capital mapping in Task A.",
        "- Original note/title text retained; comparison codes use Arabic/Persian normalization only. note_raw preserves source note number text.",
        f"- Exact duplicate nonblank mapping rows: {len(records) - len({tuple(text(c) for c in v) for _, v in records})}.",
        f"- Original type values: {sorted({text(v[5]) for _, v in records})}.",
        "",
        "## Status counts",
        *[f"- {k}: {v}" for k, v in sorted(counts.items())],
        "",
        "## Ledger facts (raw XML decimal precision; blanks contribute no movement)",
        "```json",
        json.dumps(facts, ensure_ascii=False, indent=2),
        "```",
        "",
        "## Unresolved mapping rows and matching closing balances",
        "No Unresolved rows are dropped or zeroed. Match includes supplied type/T1/T4/capital discriminator; blank discriminator is wildcard.",
        "| source row | account | type | T1 | T4 | capital | ledger | year | matching closing rial | all types account closing rial |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in output:
        if r["note_status"] != "Unresolved":
            continue
        for name, values in detail.items():
            for year in facts[name]["years"]:
                balance = sum(
                    v
                    for (y, a, t, t1, t4, cap), v in values.items()
                    if y == year
                    and a == r["account_code"]
                    and t == r["entry_type"]
                    and (not r["t1_code"] or t1 == r["t1_code"])
                    and (not r["t4_code"] or t4 == r["t4_code"])
                    and (not r["cap_class"] or cap == r["cap_class"])
                )
                lines.append(
                    "| "
                    + " | ".join(
                        [
                            r["source_row"],
                            r["account_code"],
                            r["entry_type"],
                            r["t1_code"],
                            r["t4_code"],
                            r["cap_class"],
                            name,
                            year,
                            str(balance),
                            str(
                                sum(
                                    v
                                    for (y, a, _), v in totals[name].items()
                                    if y == year and a == r["account_code"]
                                )
                            ),
                        ]
                    )
                    + " |"
                )
    groups = defaultdict(list)
    for r in output:
        groups[r["account_code"], r["entry_type"]].append(r)
    lines += [
        "",
        "## Multi-note keys and discriminators",
        "| account/type | notes | varying discriminators | unique refined key |",
        "|---|---|---|---|",
    ]
    for group, items in sorted(groups.items()):
        notes = sorted({r["note_number"] for r in items})
        if len(notes) > 1:
            varying = [
                field
                for field in ("t1_code", "t4_code", "cap_class")
                if len({r[field] for r in items}) > 1
            ]
            unique = len(
                {
                    tuple(r[f] for f in ("t1_code", "t4_code", "cap_class"))
                    for r in items
                }
            ) == len(items)
            lines.append(f"| {group} | {notes} | {varying} | {unique} |")
    lines += [
        "",
        "## Coverage and exclusive row classes",
        "Classes are mapping disposition, not authorization to post financial output. Ambiguous matched statuses stay Unresolved.",
        "Every nonzero row is assigned exactly once; ledger accounts absent from mapping remain Unresolved unless pack-excluded.",
    ]
    mapped = {r["account_code"] for r in output}
    for name, values in totals.items():
        accounts = {k[1] for k in values}
        lines += [
            f"- {name}: mapping codes absent: {sorted(mapped - accounts)}; ledger codes absent: {sorted(accounts - mapped)}."
        ]
        classes = Counter()
        with ledger_cache(root / "data/source_ledgers" / name, scratch).open(
            encoding="utf-8"
        ) as stream:
            for row in csv.DictReader(stream):
                if not any(
                    Decimal(row[c] or "0")
                    for c in ("OPENING", "Debit", "Credit", "CLOSING")
                ):
                    continue
                account, kind = key(row["حساب"]), key(row["نوع"]).upper()
                matches = [
                    r
                    for r in groups[account, kind]
                    if all(
                        not r[f] or r[f] == key(row[c])
                        for f, c in [
                            ("t1_code", "T1_CODE"),
                            ("t4_code", "T4_CODE"),
                            ("cap_class", "جاری / سرمایه ای"),
                        ]
                    )
                ]
                statuses = {r["note_status"] for r in matches}
                status = (
                    "ExcludedSystem"
                    if account in policy["excluded_system"]
                    else "EquityOnly"
                    if account in policy["equity_only"]
                    else next(iter(statuses))
                    if len(statuses) == 1
                    else "Unresolved"
                )
                classes[status] += 1
        assert sum(classes.values()) == rows_by_ledger[name][1]
        lines.append(
            f"- {name}: nonzero row classes {dict(sorted(classes.items()))}; total={sum(classes.values())}; exclusive=True."
        )
    names = sorted(totals)
    common = sorted(set(facts[names[0]]["years"]) & set(facts[names[1]]["years"]))
    for year in common:
        keys = {k for name in names for k in totals[name] if k[0] == year}
        mismatches = [
            {"key": k, "values": [str(totals[n][k]) for n in names]}
            for k in sorted(keys)
            if len({totals[n][k] for n in names}) > 1
        ]
        lines.append(
            f"- Shared year {year}: {len(keys)} account/type keys; mismatches={len(mismatches)}."
        )
        if mismatches:
            lines += [
                "```json",
                json.dumps(mismatches, ensure_ascii=False, indent=2),
                "```",
            ]
    for official in sorted(
        (root / "data/official_statements").glob("financial_*.xlsx")
    ):
        wb = load_workbook(official, read_only=True, data_only=False)
        number = sum(
            cell.data_type == "f" for sheet in wb for row in sheet for cell in row
        )
        wb.close()
        lines.append(
            f"- {official.name}: actual Excel formulas={number}; no statement logic inferred."
        )
    after = protected(root)
    unchanged = all(after[p] == h for p, h in baseline.items())
    assert unchanged, "Existing protected file changed"
    lines += [
        "",
        "## Differences from supplied verified-facts list",
        "- Stored mapping extent differs from meaningful table (505x18 versus497 data rows/12 populated columns).",
        "- Raw XML balance checks, duplicate groups, unmapped accounts and source types above are authoritative for these exact input hashes; differences from work-order estimates are NOT silently reconciled.",
        "- In particular account8501 placeholder typeE does not match ledger typeO. Both matched-type and all-types account balances are shown; nonzero amounts remain Unresolved, not suppressed.",
        "- Classification is exclusive disposition only, NOT proof that refined mapping keys identify exactly one note. Overlapping/wildcard mapping rules are not resolved by invention.",
    ]
    lines += [
        "",
        "## Existing protected hashes unchanged",
        *[f"- `{h}` `{p}`" for p, h in baseline.items()],
        "",
        "## Source caveats",
        "- Formula-string columns remain uninterpreted text keys; no financial rules inferred.",
        "- NoNote pairing tested using all types in each source year; per-row unmapped/multiple-status matches remain explicit Unresolved.",
        "- Missing balances in source XML are not invented source zeros; only aggregation treats absence as no contribution.",
        "- Existing files checked by SHA-256; only new cleaned CSV added under data/.",
    ]
    (root / "docs/mapping_cleanup_report.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
    (scratch / "hashes-after.json").write_text(
        json.dumps({p: after[p] for p in baseline}, indent=2) + "\n"
    )
    print(
        f"READY_FOR_REVIEW rows={len(output)} statuses={dict(sorted(counts.items()))} protected={len(baseline)} unchanged={unchanged}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parents[1]
    )
    parser.add_argument("--scratch", type=Path, default=Path(".cache/wo-a"))
    args = parser.parse_args()
    run(args.root.resolve(), args.scratch.resolve())
