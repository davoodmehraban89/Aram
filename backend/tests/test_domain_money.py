"""Exact-money tests (P-02, D-03, OD-03), including Hypothesis property tests."""

from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlalchemy.exc import StatementError

from aram_backend.domain.money import (
    Rial,
    allocate_remainder,
    round_half_up,
)

rial = Rial()


class TestRialRoundTrip:
    @given(st.integers(min_value=-(10**18 - 1), max_value=10**18 - 1))
    @settings(max_examples=300)
    def test_exact_roundtrip_up_to_18_digits(self, n):
        value = Decimal(n)
        stored = rial.process_bind_param(value, dialect=None)
        assert isinstance(stored, int)
        assert rial.process_result_value(stored, dialect=None) == value

    def test_none_roundtrip(self):
        assert rial.process_bind_param(None, dialect=None) is None
        assert rial.process_result_value(None, dialect=None) is None

    def test_float_rejected(self):
        with pytest.raises(TypeError):
            rial.process_bind_param(1.5, dialect=None)

    def test_fractional_rial_rejected(self):
        with pytest.raises(ValueError):
            rial.process_bind_param(Decimal("1.5"), dialect=None)

    def test_non_finite_rejected(self):
        with pytest.raises(ValueError):
            rial.process_bind_param(Decimal("NaN"), dialect=None)

    def test_int_and_text_accepted(self):
        assert rial.process_bind_param(100, dialect=None) == 100
        assert rial.process_bind_param("100", dialect=None) == 100

    def test_large_rial_no_silent_rounding(self):
        big = Decimal("10823163409740108")
        assert (
            rial.process_result_value(rial.process_bind_param(big, dialect=None), dialect=None)
            == big
        )


class TestRoundHalfUp:
    def test_half_up(self):
        assert round_half_up(Decimal("2.5")) == Decimal("3")
        assert round_half_up(Decimal("2.4")) == Decimal("2")
        assert round_half_up(Decimal("-2.5")) == Decimal("-3")

    def test_places(self):
        assert round_half_up(Decimal("1.2345"), 2) == Decimal("1.23")
        assert round_half_up(Decimal("1.2355"), 2) == Decimal("1.24")


class TestAllocateRemainder:
    def test_rows_sum_to_rounded_total(self):
        values = [Decimal("0.5"), Decimal("0.5"), Decimal("0.5")]
        total = sum(values)
        result = allocate_remainder(values, total, 0)
        assert sum(result) == round_half_up(total, 0)

    def test_empty(self):
        assert allocate_remainder([], Decimal(0), 0) == []

    @given(
        st.lists(
            st.integers(min_value=-(10**9), max_value=10**9).map(lambda x: Decimal(x) / 100),
            min_size=1,
            max_size=25,
        )
    )
    @settings(max_examples=200)
    def test_property_sum_matches_rounded_total(self, values):
        total = sum(values)
        for places in (0, 2):
            result = allocate_remainder(values, total, places)
            assert sum(result) == round_half_up(total, places)
            assert len(result) == len(values)


class TestP02NoSilentRoundingGuard:
    """Owner-audit regression: fractional rial must fail loudly, never round."""

    @pytest.mark.parametrize("bad", ["1.5", "100.5", "100.0001", "0.1", "-2.25"])
    def test_fractional_text_rejected_not_rounded(self, bad):
        with pytest.raises(ValueError):
            rial.process_bind_param(bad, dialect=None)

    def test_boundary_half_rial_rejected(self):
        # 100.5 must NOT become 100 or 101; it must raise.
        with pytest.raises(ValueError):
            rial.process_bind_param(Decimal("100.5"), dialect=None)

    def test_fractional_through_orm_rejected(self, session):
        from aram_backend.ingestion import register_source_document
        from aram_backend.models import Company, FiscalYear, LedgerBalance

        company = Company(code="P02", name="x")
        session.add(company)
        session.flush()
        year = FiscalYear(company_id=company.id, year=1404)
        session.add(year)
        session.flush()
        source = register_source_document(
            session,
            year_id=year.id,
            filename="l.xlsx",
            document_type="general_ledger",
            content=b"p02",
        )
        session.flush()
        session.add(
            LedgerBalance(
                year_id=year.id,
                source_document_id=source.id,
                source_sheet="Source",
                source_row=3,
                account_full_code="148348",
                account_name="x",
                closing=Decimal("100.5"),
            )
        )
        with pytest.raises(StatementError, match="fractional rial"):
            session.flush()
        session.rollback()

    def test_fractional_csv_import_fails_loudly(self, session):
        from aram_backend.ingestion import register_source_document
        from aram_backend.ledger_parser import parse_general_ledger_csv
        from aram_backend.models import Company, FiscalYear
        from aram_backend.services.ledger_import import import_ledger_balances

        company = Company(code="P02C", name="x")
        session.add(company)
        session.flush()
        year = FiscalYear(company_id=company.id, year=1404)
        session.add(year)
        session.flush()
        source = register_source_document(
            session,
            year_id=year.id,
            filename="l.csv",
            document_type="general_ledger",
            content=b"p02c",
        )
        session.flush()
        csv = (
            "حساب,kol,ACCOUNT_NAME,year,نوع,T1_CODE,T2_CODE,T3_CODE,T4_CODE,OPENING,Debit,Credit,CLOSING\n"
            "8348,14,x,1404,O,,,,,0,100.5,0,100.5\n"
        ).encode()
        records = list(parse_general_ledger_csv(csv))
        with pytest.raises(StatementError, match="fractional rial"):
            import_ledger_balances(
                session, year_id=year.id, source_document_id=source.id, records=records
            )
        session.rollback()
