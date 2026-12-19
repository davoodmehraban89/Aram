"""Authenticated opt-in import for the Pilot v0.2 workbook."""

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from aram_backend.auth import current_user, require_launch
from aram_backend.config import get_settings
from aram_backend.database import get_session
from aram_backend.models import User
from aram_backend.services.pilot_v02_import import import_pilot_v02
from aram_backend.services.source_store import SourceStore, SourceStoreError
from aram_backend.workspace_api import _engine, _writer

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_launch)])
MAX_UPLOAD = 25 * 1024 * 1024


@router.post("/companies/{company_id}/pilot-workbook-v02/import")
def import_workbook(
    company_id: int,
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
    user: User = Depends(current_user),
) -> dict:
    _writer(user)
    content = file.file.read(MAX_UPLOAD + 1)
    if len(content) > MAX_UPLOAD:
        raise HTTPException(413, "حجم فایل بیش از حد مجاز است.")
    settings = get_settings()
    try:
        receipt = import_pilot_v02(
            _engine(session),
            company_id=company_id,
            content=content,
            store=SourceStore(settings.source_store_root),
            filename=file.filename or "",
            actor=str(user.id),
            excluded_system_accounts=settings.pilot_excluded_system_accounts,
        )
    except SourceStoreError as exc:
        raise HTTPException(503, "ذخیرهٔ فایل منبع ممکن نشد.") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    return {
        "company_id": receipt["company_id"],
        "file_hash": receipt["file_hash"],
        "periods": [
            {
                **{key: value for key, value in period.items() if key != "mapping_effects"},
                "unresolved": sum(
                    effect["note_status"] == "Unresolved" for effect in period["mapping_effects"]
                ),
            }
            for period in receipt["periods"]
        ],
    }
