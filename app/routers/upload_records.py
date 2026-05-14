from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.upload_record import UploadRecord
from app.schemas.order import UploadRecordItem, UploadRecordListResponse

router = APIRouter()


@router.get("/upload-records", response_model=UploadRecordListResponse)
def list_upload_records(
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(15, ge=1, le=100),
):
    """上传记录：文件名、上传人、上传时间、解析状态、成功/失败条数（及备注）。"""
    total = int(db.scalar(select(func.count()).select_from(UploadRecord)) or 0)
    stmt = (
        select(UploadRecord)
        .order_by(UploadRecord.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = list(db.scalars(stmt).all())
    return UploadRecordListResponse(
        total=total,
        page=page,
        page_size=page_size,
        items=[UploadRecordItem.model_validate(r) for r in rows],
    )
