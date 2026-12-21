"""WO-A: actual transactions and authenticated v0.2 entry point."""

from hashlib import sha256

import pytest
from openpyxl import load_workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aram_backend.models import AuditEntry, Company, FiscalYear, LedgerBalance, SourceDocument
from aram_backend.pilot_workbook_v02 import HEADERS_V02
from aram_backend.services.audit import verify_chain
from aram_backend.services.pilot_v02_import import import_pilot_v02
from aram_backend.services.source_store import SourceStore
from test_pilot_v02 import TEMPLATE, content
from test_workspace_api import draft_client as draft_client
from test_workspace_identity import identity_engine as identity_engine


def _company(engine):
    with Session(engine) as session:
        company = Company(code="SYNTHETIC", name="Synthetic test")
        session.add(company)
        session.flush()
        company_id = company.id
        session.add_all(FiscalYear(company_id=company_id, year=year) for year in (1403, 1404))
        session.commit()
        return company_id


def _two_years():
    book = load_workbook(TEMPLATE)
    company = [cell.value for cell in book["Company"][2]]
    company[HEADERS_V02["Company"].index("fiscal_year")] = 1403
    book["Company"].append(company)
    raw = dict(zip(HEADERS_V02["Accounts"], (c.value for c in book["Accounts"][2]), strict=True))
    for changes in (
        {"source_row": 4, "entry_type": "E", "detail5_code": "009", "detail5_name": "T5"},
        {
            "source_row": 3,
            "fiscal_year": 1403,
            "detail5_code": "001",
            "detail5_name": "Old T5",
            "debit": "9007199254740993",
            "closing": "9007199254740993",
        },
    ):
        row = raw | changes
        book["Accounts"].append([row[key] for key in HEADERS_V02["Accounts"]])
    return content(book)


def test_atomic_import_keeps_both_years_t5_origin_and_idempotent_receipt(identity_engine, tmp_path):
    company = _company(identity_engine)
    content_bytes = _two_years()
    args = dict(
        company_id=company,
        content=content_bytes,
        store=SourceStore(tmp_path / "store"),
        filename="synthetic-pilot-v02.xlsx",
        actor="synthetic",
    )
    receipt = import_pilot_v02(identity_engine, **args)
    assert import_pilot_v02(identity_engine, **args) == receipt
    assert receipt["file_hash"] == sha256(content_bytes).hexdigest()
    assert [(p["fiscal_year"], p["comparative"], p["raw_rows"]) for p in receipt["periods"]] == [
        (1403, True, 1),
        (1404, False, 2),
    ]
    assert [effect["source_row"] for effect in receipt["periods"][1]["mapping_effects"]] == [3, 4]
    with Session(identity_engine) as session:
        rows = session.scalars(select(LedgerBalance).order_by(LedgerBalance.source_row)).all()
        assert [(r.source_sheet, r.source_row, r.entry_type, r.detail5_code) for r in rows] == [
            ("Accounts", 2, "O", ""),
            ("Accounts", 3, "E", "009"),
            ("Accounts", 4, "O", "001"),
        ]
        assert rows[2].closing == 9007199254740993 and rows[2].detail5_name == "Old T5"
        assert len({r.year_id for r in rows}) == 2
        assert session.scalar(select(func.count()).select_from(SourceDocument)) == 2
        assert session.scalar(select(func.count()).select_from(AuditEntry)) == 1
        assert verify_chain(session)


def test_late_audit_failure_rolls_back_both_years(identity_engine, tmp_path, monkeypatch):
    from aram_backend.services import pilot_v02_import

    company = _company(identity_engine)

    def fail_after_writes(session, **kwargs):
        assert session.scalar(select(func.count()).select_from(LedgerBalance)) == 3
        raise RuntimeError("synthetic transaction failure")

    monkeypatch.setattr(pilot_v02_import, "append_entry", fail_after_writes)
    with pytest.raises(RuntimeError, match="synthetic transaction failure"):
        import_pilot_v02(
            identity_engine,
            company_id=company,
            content=_two_years(),
            store=SourceStore(tmp_path / "store"),
            filename="synthetic.xlsx",
            actor="synthetic",
        )
    with Session(identity_engine) as session:
        for model in (LedgerBalance, SourceDocument, AuditEntry):
            assert session.scalar(select(func.count()).select_from(model)) == 0


def test_http_import_uses_selected_company_and_registered_v02_contract(
    draft_client, identity_engine, tmp_path, monkeypatch
):
    from aram_backend.config import Settings

    monkeypatch.setattr(
        "aram_backend.pilot_v02_api.get_settings",
        lambda: Settings(source_store_root=str(tmp_path / "store")),
    )
    company = _company(identity_engine)
    path = f"/api/v1/companies/{company}/pilot-workbook-v02/import"
    v01 = TEMPLATE.with_name("Aram_Pilot_Input_and_Mapping_Template_v0.1.xlsx")
    assert (
        draft_client.post(path, files={"file": ("sample.xlsx", v01.read_bytes())}).status_code
        == 422
    )
    files = {"file": ("sample.xlsx", _two_years())}
    first = draft_client.post(path, files=files)
    assert first.status_code == 200, first.text
    assert draft_client.post(path, files=files).json() == first.json()
    assert (
        draft_client.post(path.replace(f"/{company}/", "/99999/"), files=files).status_code == 422
    )


def test_t5_upgrade_preserves_existing_rows_and_nonempty_downgrade_refuses(
    identity_engine, tmp_path
):
    from alembic import command
    from sqlalchemy import text

    from aram_backend.services.schema import alembic_config, upgrade_to_head

    company = _company(identity_engine)
    store = SourceStore(tmp_path / "store")
    import_pilot_v02(
        identity_engine,
        company_id=company,
        content=TEMPLATE.read_bytes(),
        store=store,
        filename="original.xlsx",
        actor="synthetic",
    )
    url = identity_engine.url.render_as_string(hide_password=False).replace("%3D", "=")
    cfg = alembic_config(url)
    command.downgrade(cfg, "20261203_21")
    with identity_engine.connect() as connection:
        assert connection.execute(
            text("SELECT closing, source_row, entry_type FROM ledger_balances")
        ).all() == [(1, 2, "O")]
    assert upgrade_to_head(url) == "20261221_14"
    import_pilot_v02(
        identity_engine,
        company_id=company,
        content=_two_years(),
        store=store,
        filename="with-t5.xlsx",
        actor="synthetic",
    )
    with pytest.raises(RuntimeError, match="detail level 5 is populated"):
        command.downgrade(cfg, "20261203_21")
    with Session(identity_engine) as session:
        assert (
            session.scalar(
                select(LedgerBalance.detail5_name).where(LedgerBalance.detail5_code == "001")
            )
            == "Old T5"
        )
