from aram_backend.domain.mapping_resolution import (
    MappingCandidate,
    MappingResolutionStatus,
    MappingResolver,
)


def candidate(
    identifier=1,
    *,
    source_row=2,
    account_code="008161",
    entry_type="O",
    t1_code="01",
    t4_code="004",
    cap_class="جاری",
    note_number="12",
    note_title="عنوان یادداشت",
    subnote_title="شرح فرعی",
):
    return MappingCandidate(
        id=identifier,
        source_row=source_row,
        account_code=account_code,
        entry_type=entry_type,
        t1_code=t1_code,
        t4_code=t4_code,
        cap_class=cap_class,
        note_number=note_number,
        note_title=note_title,
        subnote_title=subnote_title,
    )


def resolve(*candidates, **overrides):
    key = {
        "account_code": "008161",
        "entry_type": "O",
        "t1_code": "01",
        "t4_code": "004",
        "cap_class": "جاری",
    }
    key.update(overrides)
    return MappingResolver(candidates).resolve(**key)


def test_exact_four_discriminator_match_returns_original_mapping_row():
    row = candidate(source_row=18)
    result = resolve(row)
    assert result.status is MappingResolutionStatus.MATCHED
    assert result.entry == row
    assert result.candidate_ids == (1,)
    assert result.candidate_source_rows == (18,)


def test_blank_mapping_discriminators_are_wildcards():
    row = candidate(t1_code="", t4_code="", cap_class="")
    result = resolve(row, t1_code="99", t4_code="88", cap_class="سرمایه ای")
    assert result.status is MappingResolutionStatus.MATCHED
    assert result.entry.id == 1


def test_overlapping_exact_and_wildcard_rows_are_ambiguous_not_priority_guessed():
    exact = candidate(2, source_row=30)
    wildcard = candidate(1, source_row=10, t1_code="", t4_code="", cap_class="")
    result = resolve(exact, wildcard)
    assert result.status is MappingResolutionStatus.AMBIGUOUS
    assert result.entry is None
    assert result.candidate_ids == (1, 2)
    assert result.candidate_source_rows == (10, 30)


def test_nonblank_discriminators_must_match_exactly():
    result = resolve(candidate(t1_code="02"))
    assert result.status is MappingResolutionStatus.UNMATCHED
    assert result.candidate_ids == ()


def test_account_and_entry_type_are_exact_and_leading_zeroes_are_significant():
    assert resolve(candidate(account_code="8161")).status is MappingResolutionStatus.UNMATCHED
    assert resolve(candidate(entry_type="E")).status is MappingResolutionStatus.UNMATCHED
    assert resolve(candidate(), account_code="8161").status is MappingResolutionStatus.UNMATCHED


def test_persian_and_arabic_digits_and_letters_are_normalized_without_numeric_coercion():
    row = candidate(account_code="۰۰۸۱۶۱", t1_code="٠١", t4_code="۰۰۴", cap_class="جاري")
    result = resolve(
        row,
        account_code="008161",
        t1_code="01",
        t4_code="004",
        cap_class="جاری",
        entry_type="o",
    )
    assert result.status is MappingResolutionStatus.MATCHED


def test_unique_mapping_row_with_blank_note_number_is_incomplete_not_silently_mapped():
    result = resolve(candidate(note_number=""))
    assert result.status is MappingResolutionStatus.INCOMPLETE
    assert result.entry.id == 1


def test_duplicate_candidates_remain_ambiguous_even_when_their_destination_text_matches():
    first = candidate(2, source_row=20)
    second = candidate(1, source_row=10)
    result = resolve(first, second)
    assert result.status is MappingResolutionStatus.AMBIGUOUS
    assert result.candidate_ids == (1, 2)


def test_excel_error_in_subnote_is_incomplete_not_a_financial_destination():
    row = candidate(subnote_title="#N/A")
    result = resolve(row)
    assert result.status is MappingResolutionStatus.INCOMPLETE
    assert result.entry == row
    assert result.candidate_ids == (1,)
