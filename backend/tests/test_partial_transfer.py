from dataclasses import replace

import pytest

from aram_backend.domain.partial_transfer import (
    Destination,
    SourceBalance,
    TransferError,
    plan_partial_transfer,
    project_allocations,
)


def origin() -> Destination:
    return Destination(1, 7, 11, "008161", "12", "Original")


def target() -> Destination:
    return Destination(1, 7, 12, "008161", "13", "Other subnote")


def source(amount: int = -1000) -> SourceBalance:
    return SourceBalance(9, 15, origin(), amount)


def decide(balance, destination=None, *, amount=300, key="synthetic-transfer", prior=()):
    return plan_partial_transfer(
        balance,
        destination or target(),
        amount_rial=amount,
        request_key=key,
        reason="Documented reclassification",
        evidence="Synthetic memo 01",
        prior=prior,
    )


@pytest.mark.parametrize("balance", [-1000, 1000])
def test_signed_partial_transfer_conserves_raw_balance(balance):
    raw = source(balance)
    decision = decide(raw)
    sign = 1 if balance > 0 else -1
    assert decision.plan.legs == ((11, -sign * 300), (12, sign * 300))
    assert decision.remaining_rial == 700
    assert not decision.replayed
    amounts = project_allocations(raw, [decision.plan])
    assert amounts == {11: sign * 700, 12: sign * 300}
    assert sum(amounts.values()) == balance
    assert raw.closing_rial == balance


def test_transfer_to_another_account_and_multiple_destinations():
    raw = source()
    first = decide(raw).plan
    other_account = replace(target(), mapping_entry_id=13, account_code="009999")
    second = decide(raw, other_account, amount=200, key="second", prior=[first])
    assert second.remaining_rial == 500
    assert project_allocations(raw, [first, second.plan]) == {11: -500, 12: -300, 13: -200}
    third = decide(raw, amount=500, key="third", prior=[first, second.plan])
    assert third.remaining_rial == 0
    assert project_allocations(raw, [first, second.plan, third.plan]) == {11: 0, 12: -800, 13: -200}


def test_exact_replay_and_conflicting_reuse():
    raw = source()
    first = decide(raw).plan
    replay = decide(raw, prior=[first])
    assert replay.replayed and replay.plan == first
    assert replay.remaining_rial == 700
    with pytest.raises(TransferError, match="different transfer"):
        decide(raw, amount=301, prior=[first])
    with pytest.raises(TransferError, match="different transfer"):
        decide(raw, replace(target(), subnote_title="Changed"), prior=[first])
    with pytest.raises(TransferError, match="duplicate request"):
        project_allocations(raw, [first, first])


@pytest.mark.parametrize("amount", [0, -1, True, 2.5, "300", 2**63])
def test_reject_invalid_amount(amount):
    with pytest.raises(TransferError, match="positive exact rial"):
        decide(source(), amount=amount)


def test_refuse_over_transfer_and_zero_balance():
    raw = source()
    first = decide(raw).plan
    with pytest.raises(TransferError, match="free source balance"):
        decide(raw, amount=701, key="second", prior=[first])
    with pytest.raises(TransferError, match="free source balance"):
        decide(source(0), amount=1)


@pytest.mark.parametrize("status", ["incomplete", "unmatched", "ambiguous"])
def test_unresolved_source_is_not_silently_allocated(status):
    with pytest.raises(TransferError, match="unresolved"):
        decide(replace(source(), mapping_status=status))


@pytest.mark.parametrize(
    ("destination", "message"),
    [
        (replace(target(), year_id=2), "another period"),
        (replace(target(), mapping_version_id=8), "another period"),
        (replace(target(), mapping_entry_id=11), "must differ"),
        (replace(target(), mapping_entry_id=0), "identity"),
        (replace(target(), note_number=""), "incomplete"),
        (replace(target(), subnote_title="#N/A"), "incomplete"),
    ],
)
def test_refuse_wrong_destination(destination, message):
    with pytest.raises(TransferError, match=message):
        decide(source(), destination)


@pytest.mark.parametrize(
    ("key", "reason", "evidence", "message"),
    [
        ("", "reason", "memo", "request key"),
        ("x" * 129, "reason", "memo", "request key"),
        ("key", " ", "memo", "reason and evidence"),
        ("key", "reason", "", "reason and evidence"),
    ],
)
def test_documentation_required(key, reason, evidence, message):
    with pytest.raises(TransferError, match=message):
        plan_partial_transfer(
            source(),
            target(),
            amount_rial=1,
            request_key=key,
            reason=reason,
            evidence=evidence,
        )


def test_reject_wrong_source_or_overdrawn_history():
    raw = source()
    first = decide(raw).plan
    with pytest.raises(TransferError, match="another source"):
        decide(replace(raw, ledger_row_id=16), prior=[first])
    with pytest.raises(TransferError, match="history exceeds"):
        project_allocations(raw, [replace(first, amount_rial=1001)])


@pytest.mark.parametrize("balance", [True, 1.5, 2**63, -(2**63) - 1])
def test_source_amount_must_be_exact_signed_rial(balance):
    with pytest.raises(TransferError, match="exact signed rial"):
        decide(source(balance))


def test_large_rial_amount_has_no_float_rounding():
    raw = source(-9007199254740993)
    plan = decide(raw, amount=9007199254740992).plan
    assert project_allocations(raw, [plan]) == {11: -1, 12: -9007199254740992}


def test_signed_64_bit_minimum_can_be_projected_in_two_transfers():
    raw = source(-(2**63))
    first = decide(raw, amount=2**63 - 1).plan
    second = decide(raw, amount=1, key="last-rial", prior=[first]).plan
    assert project_allocations(raw, [first, second]) == {11: 0, 12: -(2**63)}
