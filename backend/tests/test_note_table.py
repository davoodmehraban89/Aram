"""Note-table engine: L/D/M cell sources + safe derivation (B1-05; ADR-041)."""

from __future__ import annotations

import pytest

from aram_backend.domain.note_table import (
    NoteTableError,
    build_note_table,
    parse_note_table,
)


def _spec() -> dict:
    return {
        "note": "5",
        "kind": "K7",
        "cells": [
            {"row": 10, "col": 9, "source": "L", "ref": "618526"},
            {"row": 11, "col": 9, "source": "M", "ref": "rev.provincial"},
            {"row": 13, "col": 9, "source": "D", "ref": "R10C9+R11C9"},
        ],
    }


class TestValidation:
    def test_valid(self):
        spec = parse_note_table(_spec())
        assert spec.kind == "K7"
        assert spec.cell(13, 9).source == "D"

    def test_all_kinds(self):
        for k in ("K1", "K2", "K3", "K4", "K5", "K6", "K7", "K8", "K9"):
            raw = _spec()
            raw["kind"] = k
            assert parse_note_table(raw).kind == k

    def test_bad_kind(self):
        raw = _spec()
        raw["kind"] = "K99"
        with pytest.raises(NoteTableError, match="kind"):
            parse_note_table(raw)

    def test_bad_source(self):
        raw = _spec()
        raw["cells"][0]["source"] = "Z"
        with pytest.raises(NoteTableError, match="source"):
            parse_note_table(raw)

    def test_duplicate_position(self):
        raw = _spec()
        raw["cells"].append({"row": 10, "col": 9, "source": "L", "ref": "x"})
        with pytest.raises(NoteTableError, match="duplicate"):
            parse_note_table(raw)

    def test_non_integer_position(self):
        raw = _spec()
        raw["cells"][0]["row"] = "10"
        with pytest.raises(NoteTableError, match="integers"):
            parse_note_table(raw)

    def test_derived_self_reference(self):
        raw = _spec()
        raw["cells"][2]["ref"] = "R13C9+R10C9"
        with pytest.raises(NoteTableError, match="itself"):
            parse_note_table(raw)

    def test_derived_malformed(self):
        raw = _spec()
        raw["cells"][2]["ref"] = "R10C9+foo"
        with pytest.raises(NoteTableError, match="malformed|trailing"):
            parse_note_table(raw)

    def test_missing_ref(self):
        raw = _spec()
        raw["cells"][0]["ref"] = ""
        with pytest.raises(NoteTableError, match="ref"):
            parse_note_table(raw)


class TestBuild:
    def test_ledger_cell(self):
        spec = parse_note_table(_spec())
        vals = build_note_table(spec, {"618526": 243097686}, {"rev.provincial": 100})
        assert vals[(10, 9)] == 243097686

    def test_manual_cell(self):
        spec = parse_note_table(_spec())
        vals = build_note_table(spec, {"618526": 1}, {"rev.provincial": 216696514})
        assert vals[(11, 9)] == 216696514

    def test_absent_manual_is_undetermined(self):
        spec = parse_note_table(_spec())
        vals = build_note_table(spec, {"618526": 1}, {})
        assert vals[(11, 9)] is None
        # derived cell with an undetermined operand is also undetermined.
        assert vals[(13, 9)] is None

    def test_derived_sum_and_dependency_order(self):
        raw = {
            "note": "7",
            "kind": "K1",
            "cells": [
                {"row": 19, "col": 13, "source": "D", "ref": "R8C13+R10C13"},
                {"row": 8, "col": 13, "source": "L", "ref": "a"},
                {"row": 10, "col": 13, "source": "L", "ref": "b"},
            ],
        }
        spec = parse_note_table(raw)
        vals = build_note_table(spec, {"a": 5968033, "b": 1944705}, {})
        assert vals[(19, 13)] == 5968033 + 1944705

    def test_derived_subtraction(self):
        raw = {
            "note": "7",
            "kind": "K1",
            "cells": [
                {"row": 0, "col": 0, "source": "L", "ref": "total"},
                {"row": 1, "col": 0, "source": "L", "ref": "overhead"},
                {"row": 2, "col": 0, "source": "D", "ref": "R0C0-R1C0"},
            ],
        }
        vals = build_note_table(
            parse_note_table(raw), {"total": 133407326, "overhead": 123355486}, {}
        )
        assert vals[(2, 0)] == 10051840

    def test_derived_cycle_detected(self):
        raw = {
            "note": "x",
            "kind": "K1",
            "cells": [
                {"row": 0, "col": 0, "source": "D", "ref": "R1C0"},
                {"row": 1, "col": 0, "source": "D", "ref": "R0C0"},
            ],
        }
        with pytest.raises(NoteTableError, match="cycle"):
            build_note_table(parse_note_table(raw), {}, {})

    def test_absent_ledger_is_undetermined(self):
        spec = parse_note_table(_spec())
        vals = build_note_table(spec, {}, {"rev.provincial": 1})
        assert vals[(10, 9)] is None
