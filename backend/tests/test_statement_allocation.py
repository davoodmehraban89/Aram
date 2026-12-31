"""Conservative single-destination selection for the legacy statement builder."""

from collections.abc import Iterable, Mapping


class AmbiguousStatementTarget(ValueError):
    """The row cannot be assigned to exactly one existing note."""


def resolve_statement_target(
    targets: Iterable[int], note_numbers: Mapping[int, str], source_note: str | None
) -> int | None:
    """Return one stable note ID, or refuse a conflicting assignment.

    Repeated rules for the same note must not multiply a ledger amount.
    A source note number may disambiguate distinct IDs, but only uniquely.
    """
    unique = tuple(dict.fromkeys(targets))
    if not unique:
        return None
    if any(target not in note_numbers for target in unique):
        raise AmbiguousStatementTarget("mapping target does not belong to this fiscal year")
    if len(unique) == 1:
        return unique[0]
    matches = [target for target in unique if note_numbers[target] == source_note]
    if len(matches) == 1:
        return matches[0]
    raise AmbiguousStatementTarget("mapping has no unique destination")


def test_blank_source_note_cannot_disambiguate_blank_note_number():
    with pytest.raises(AmbiguousStatementTarget):
        resolve_statement_target([10, 20], {10: "", 20: "19-2"}, "")
