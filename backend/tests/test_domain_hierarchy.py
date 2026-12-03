"""Bidirectional hierarchy conversion tests (D-10, OD-01, ADR-014)."""

from aram_backend.domain.hierarchy import (
    AccountLevels,
    account_level,
    canonical_full_code,
    ledger_to_pilot,
    pilot_to_ledger,
    reconstruct_full_code,
)


class TestLedgerToPilot:
    def test_evidence_based_mapping(self):
        levels = ledger_to_pilot(kol=14, hesab=8348, t1=117001, t2="22200000000899", row=2)
        assert levels.general_code == "14"
        assert levels.subsidiary_code == "8348"
        assert levels.detail1_code == "117001"
        assert levels.detail2_code == "22200000000899"
        assert levels.detail3_code == ""
        assert levels.detail4_code == ""

    def test_canonical_full_code_is_general_plus_subsidiary(self):
        levels = ledger_to_pilot(kol=14, hesab=8348, row=2)
        assert canonical_full_code(levels) == "148348"

    def test_leading_zeros_preserved(self):
        levels = ledger_to_pilot(kol="01", hesab="0101", row=2)
        assert levels.general_code == "01"
        assert levels.subsidiary_code == "0101"
        assert canonical_full_code(levels) == "010101"

    def test_account_level(self):
        assert account_level(ledger_to_pilot(kol=14, hesab=8348, row=2)) == "Subsidiary"
        deep = AccountLevels("14", "8348", "117001", "222", "3", "4")
        assert account_level(deep) == "Detail4"

    def test_reconstruct_concatenates_all_levels(self):
        deep = AccountLevels("14", "8348", "117001", "222", "", "")
        assert reconstruct_full_code(deep) == "148348117001222"


class TestBidirectionalRoundTrip:
    def test_roundtrip(self):
        levels = ledger_to_pilot(kol=19, hesab=8312, t1=117001, t2="22100000571471", row=5)
        back = pilot_to_ledger(levels)
        assert back["kol"] == "19"
        assert back["حساب"] == "8312"
        assert back["T1_CODE"] == "117001"
        assert back["T2_CODE"] == "22100000571471"
        again = ledger_to_pilot(
            kol=back["kol"],
            hesab=back["حساب"],
            t1=back["T1_CODE"],
            t2=back["T2_CODE"],
            t3=back["T3_CODE"],
            t4=back["T4_CODE"],
            row=5,
        )
        assert again == levels
