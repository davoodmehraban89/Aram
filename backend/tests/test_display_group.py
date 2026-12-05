"""Display-line grouping for row-unit notes (booklet 3.1 Q0-1; ADR-045).

A note's printed total is the sum of its display lines, each rounded half-up.
When the printed lines are *groups* of ledger rows (not one row each), a pack
``display_group`` rule (level + prefix_length + aliases) forms the lines. The
canonical case is printed note 7 (ledger kol 81): 37,486 rows collapse into 11
nature-of-expense lines whose individually-rounded sums give the official
62,814,143 — neither round-of-sum (62,814,142) nor round-each-raw-row reproduces
it. These tests prove the mechanism, including allocation netting via aliases,
with the real 1404 rial breakdown.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from aram_backend.domain.display_group import (
    DisplayGroupError,
    DisplayGrouping,
    parse_display_grouping,
)
from aram_backend.ingestion import register_source_document
from aram_backend.models import (
    Company,
    FiscalYear,
    LedgerBalance,
    MappingRule,
    NoteDefinition,
    StatementType,
)
from aram_backend.services.statement_build import StatementBuildError, build_statements

# Real 1404 kol-81 nature breakdown (gross rial + allocation-control rial), from
# a read-only probe of data/source_ledgers/source_1404.xlsx (note 6, kol 81,
# year 1404, statement_balance). net = gross + alloc; the official printed line
# is round_half_up(net / 1e6). Sum of the 12 non-zero lines = 62,814,143.
_NOTE7_GROUPS = [
    # (nature, gross_rial, alloc_rial)
    ("2111", 56_554_069_320_528, -50_586_036_736_985),
    ("2112", 16_441_486_149_444, -15_088_597_383_401),
    ("2113", 6_496_424_408_650, -6_293_511_826_756),
    ("2114", 296_837_184_806, -234_505_974_378),
    ("2116", 14_254_735_473_340, -13_223_384_472_307),
    ("2117", 8_365_910_142_942, -7_655_669_594_322),
    ("2118", 94_003_741_298_874, -86_447_339_492_894),
    ("2119", 177_272_728_557, -113_320_800_388),
    ("2120", 96_367_607_500, -88_609_217_034),
    ("2121", 74_553_503, -5_891_628),
    ("2122", 55_750_435_755_662, -10_287_548_477_375),
    ("2128", 72_134_433_551_950, -71_739_116_551_319),
]
_NOTE7_ALIASES = {f"21400{n[2:]}": n for n, _, _ in _NOTE7_GROUPS}
_NOTE7_GROUP_CFG = {"level": "detail2", "prefix_length": 4, "aliases": _NOTE7_ALIASES}


class TestParseDisplayGrouping:
    def test_valid_minimal(self):
        g = parse_display_grouping({"level": "detail2", "prefix_length": 4})
        assert g.level == "detail2"
        assert g.prefix_length == 4
        assert g.aliases == {}

    def test_alias_wins_over_prefix(self):
        g = parse_display_grouping(
            {"level": "detail2", "prefix_length": 4, "aliases": {"2140011": "2111"}}
        )
        assert g.key("2140011") == "2111"  # alias
        assert g.key("2111012") == "2111"  # prefix
        assert g.key("2118001") == "2118"

    def test_non_dict_rejected(self):
        with pytest.raises(DisplayGroupError, match="object"):
            parse_display_grouping(["detail2"])

    def test_bad_level_rejected(self):
        with pytest.raises(DisplayGroupError, match="level"):
            parse_display_grouping({"level": "bogus", "prefix_length": 4})

    def test_bad_prefix_rejected(self):
        for bad in (0, -1, "4", 4.0, True, None):
            with pytest.raises(DisplayGroupError, match="prefix_length"):
                parse_display_grouping({"level": "detail2", "prefix_length": bad})

    def test_bad_aliases_rejected(self):
        with pytest.raises(DisplayGroupError, match="aliases"):
            parse_display_grouping({"level": "detail2", "prefix_length": 4, "aliases": []})
        with pytest.raises(DisplayGroupError, match="non-empty"):
            parse_display_grouping(
                {"level": "detail2", "prefix_length": 4, "aliases": {"": "2111"}}
            )

    def test_frozen_dataclass(self):
        g = DisplayGrouping(level="detail2", prefix_length=4)
        with pytest.raises(AttributeError):
            g.level = "detail3"  # type: ignore[misc]


def _seed(session):
    company = Company(code="DG", name="نمونه")
    session.add(company)
    session.flush()
    year = FiscalYear(company_id=company.id, year=1404)
    session.add(year)
    session.flush()
    source = register_source_document(
        session,
        year_id=year.id,
        filename="source.xlsx",
        document_type="general_ledger",
        content=b"display-group-bytes",
    )
    session.flush()
    return year, source


def _row(session, year, source, code, closing, detail2, row):
    session.add(
        LedgerBalance(
            year_id=year.id,
            source_document_id=source.id,
            source_sheet="Source",
            source_row=row,
            import_version=1,
            account_full_code=code,
            general_code=code[:2],
            subsidiary_code=code[2:],
            detail2_code=detail2,
            account_name=f"حساب {code}",
            opening=Decimal(0),
            debit=Decimal(max(closing, 0)),
            credit=Decimal(max(-closing, 0)),
            closing=Decimal(closing),
        )
    )


def _note(session, year, number, cfg):
    note = NoteDefinition(
        year_id=year.id, note_number=number, title=f"note {number}", configuration_json=cfg
    )
    session.add(note)
    session.flush()
    return note


def _map(session, year, code, note):
    session.add(
        MappingRule(
            year_id=year.id,
            rule_key=f"{code}->{note.id}",
            account_code=code,
            target_note_id=note.id,
            mapping_type="closing",
        )
    )


def _is_total(session, result, number):
    is_stmt = next(
        s for s in result.statements if s.statement_type == StatementType.INCOME_STATEMENT
    )
    return next(ln for ln in is_stmt.lines if ln.line_label.split(" — ")[0] == number).mapped_total


class TestGroupedRowRounding:
    def test_groups_round_once_not_per_raw_row(self, session):
        year, source = _seed(session)
        # Two raw rows in the SAME nature group 2111, each 1,400,000 rial.
        # Per-raw-row rounding would give 1+1=2 MR; the group sum 2,800,000
        # rounds once to 3 MR. Grouping must give 3.
        _row(session, year, source, "818331", 1_400_000, "2111001", 3)
        _row(session, year, source, "818331", 1_400_000, "2111002", 4)
        note = _note(
            session,
            year,
            "7",
            {
                "statement": "IS",
                "section": "Expenses",
                "rounding_unit": "row",
                "display_group": {"level": "detail2", "prefix_length": 4},
            },
        )
        _map(session, year, "818331", note)
        session.flush()
        result = build_statements(session, year.id, statement_types=("IS",))
        session.commit()
        assert _is_total(session, result, "7") == Decimal(-3_000_000)

    def test_alias_nets_allocation_into_nature(self, session):
        year, source = _seed(session)
        # Gross 2111 = 5,600,000; allocation control 2140011 = -1,400,000.
        # Net group 2111 = 4,200,000 -> 4 MR (alias nets the control account).
        _row(session, year, source, "818331", 5_600_000, "2111001", 3)
        _row(session, year, source, "818331", -1_400_000, "2140011", 4)
        note = _note(
            session,
            year,
            "7",
            {
                "statement": "IS",
                "section": "Expenses",
                "rounding_unit": "row",
                "display_group": {
                    "level": "detail2",
                    "prefix_length": 4,
                    "aliases": {"2140011": "2111"},
                },
            },
        )
        _map(session, year, "818331", note)
        session.flush()
        result = build_statements(session, year.id, statement_types=("IS",))
        session.commit()
        assert _is_total(session, result, "7") == Decimal(-4_000_000)

    def test_note7_real_1404_breakdown_reproduces_official(self, session):
        year, source = _seed(session)
        row = 3
        for nature, gross, alloc in _NOTE7_GROUPS:
            _row(session, year, source, "818331", gross, nature + "000", row)
            row += 1
            _row(session, year, source, "818331", alloc, f"21400{nature[2:]}", row)
            row += 1
        note = _note(
            session,
            year,
            "7",
            {
                "statement": "IS",
                "section": "Expenses",
                "rounding_unit": "row",
                "display_group": _NOTE7_GROUP_CFG,
            },
        )
        _map(session, year, "818331", note)
        session.flush()
        result = build_statements(session, year.id, statement_types=("IS",))
        session.commit()
        # Official 1404 printed note 7 = 62,814,143 MR (IS Expenses sign -1).
        assert _is_total(session, result, "7") == Decimal(-62_814_143_000_000)

    def test_display_group_requires_row_unit(self, session):
        year, source = _seed(session)
        _row(session, year, source, "818331", 1_000_000, "2111001", 3)
        note = _note(
            session,
            year,
            "7",
            {
                "statement": "IS",
                "section": "Expenses",
                "rounding_unit": "total",
                "display_group": {"level": "detail2", "prefix_length": 4},
            },
        )
        _map(session, year, "818331", note)
        session.flush()
        with pytest.raises(StatementBuildError, match="display_group requires"):
            build_statements(session, year.id, statement_types=("IS",))

    def test_invalid_display_group_rejected(self, session):
        year, source = _seed(session)
        _row(session, year, source, "818331", 1_000_000, "2111001", 3)
        note = _note(
            session,
            year,
            "7",
            {
                "statement": "IS",
                "section": "Expenses",
                "rounding_unit": "row",
                "display_group": {"level": "bogus", "prefix_length": 4},
            },
        )
        _map(session, year, "818331", note)
        session.flush()
        with pytest.raises(StatementBuildError, match="level"):
            build_statements(session, year.id, statement_types=("IS",))
