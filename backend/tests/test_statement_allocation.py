"""Single destination selection must never duplicate a ledger amount."""

import pytest

from aram_backend.domain.statement_allocation import (
    AmbiguousStatementTarget,
    resolve_statement_target,
)


@pytest.mark.parametrize("source_note", [None, "", "999"])
def test_ambiguous_destinations_refused(source_note):
    with pytest.raises(AmbiguousStatementTarget):
        resolve_statement_target([10, 20], {10: "19-1", 20: "19-2"}, source_note)


def test_unique_source_note_resolves_one_destination():
    assert resolve_statement_target([10, 20], {10: "19-1", 20: "19-2"}, "19-2") == 20


def test_repeated_same_identity_cannot_double_count():
    assert resolve_statement_target([10, 10], {10: "19-1"}, None) == 10


def test_duplicate_display_number_is_not_a_unique_identity():
    with pytest.raises(AmbiguousStatementTarget):
        resolve_statement_target([10, 20], {10: "19-1", 20: "19-1"}, "19-1")


def test_missing_note_identity_refused():
    with pytest.raises(AmbiguousStatementTarget):
        resolve_statement_target([10], {}, None)


def test_single_destination_does_not_require_source_note():
    assert resolve_statement_target([10], {10: "19-1"}, None) == 10


def test_no_mapping_returns_none():
    assert resolve_statement_target([], {}, None) is None


def test_blank_source_note_cannot_disambiguate_blank_note_number():
    with pytest.raises(AmbiguousStatementTarget):
        resolve_statement_target([10, 20], {10: "", 20: "19-2"}, "")
