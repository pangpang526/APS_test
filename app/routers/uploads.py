from __future__ import annotations

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.order import Order
from app.models.upload_record import UploadRecord
from app.schemas.order import UploadDuplicateHint, UploadResult
from app.services.parser import dataframe_from_upload, rows_from_dataframe, validate_and_cast_row
from app.services.risk import compute_risk

router = APIRouter()

_CHUNK = 400


def _order_ids_from_raw_rows(raw_rows: list[dict]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for raw in raw_rows:
        v = raw.get("order_id")
        if v is None or (isinstance(v, float) and pd.isna(v)):
            continue
        oid = str(v).strip()
        if oid and oid not in seen:
            seen.add(oid)
            out.append(oid)
    return out


def _collect_existing_order_hints(db: Session, order_ids: list[str]) -> list[UploadDuplicateHint]:
    if not order_ids:
        return []
    by_id: dict[str, UploadDuplicateHint] = {}
    for i in range(0, len(order_ids), _CHUNK):
        chunk = order_ids[i : i + _CHUNK]
        stmt = (
            select(Order.order_id, UploadRecord.created_at, UploadRecord.uploader, UploadRecord.filename)
            .outerjoin(UploadRecord, Order.upload_record_id == UploadRecord.id)
            .where(Order.order_id.in_(chunk))
        )
        for oid, created_at, up, fn in db.execute(stmt).all():
            by_id[str(oid)] = UploadDuplicateHint(
                order_id=str(oid),
                uploaded_at=created_at,
                uploader=up,
                source_filename=fn,
            )
    return [by_id[oid] for oid in order_ids if oid in by_id]


def _format_duplicate_reject_message(hints: list[UploadDuplicateHint]) -> str:
    lines = [
        "本次上传已取消：文件中的订单号在库中均已存在，属于重复上传。",
        "各订单上次入库时的上传记录如下（上传时间、上传人、当时文件名）：",
    ]
    for h in hints:
        who = f"「{h.uploader}」" if (h.uploader and str(h.uploader).strip()) else "（当时未记录上传人）"
        if h.uploaded_at:
            when = h.uploaded_at.strftime("%Y-%m-%d %H:%M:%S")
        else:
            when = "时间不详"
        fn = (
            f"「{h.source_filename}」"
            if (h.source_filename and str(h.source_filename).strip())
            else "（历史文件名不详）"
        )
        lines.append(f"  · 订单 {h.order_id}：{when} 由 {who} 通过 {fn} 写入系统。")
    lines.append(
        "若仍需用本文件覆盖更新，请取消勾选「拒绝重复上传」后重新提交。"
    )
    return "\n".join(lines)


def _upsert_order(
    db: Session,
    row: dict,
    upload_record_id: int | None,
) -> None:
    from decimal import Decimal

    rr = compute_risk(
        order_qty=row["order_qty"],
        finished_qty=row["finished_qty"],
        inventory_qty=row["inventory_qty"],
        due_date=row["due_date"],
        daily_capacity=row["daily_capacity"],
        status=row["status"],
        priority=row["priority"],
    )
    existing = db.scalar(select(Order).where(Order.order_id == row["order_id"]))
    if existing:
        existing.customer = row["customer"]
        existing.product_model = row["product_model"]
        existing.order_qty = row["order_qty"]
        existing.finished_qty = row["finished_qty"]
        existing.due_date = row["due_date"]
        existing.daily_capacity = Decimal(row["daily_capacity"])
        existing.inventory_qty = row["inventory_qty"]
        existing.status = row["status"]
        existing.priority = row["priority"]
        existing.risk_level = rr.risk_level
        existing.risk_score = rr.risk_score
        existing.risk_reasons_json = rr.reasons
        existing.calc_detail_json = rr.detail
        existing.upload_record_id = upload_record_id
        db.add(existing)
    else:
        db.add(
            Order(
                order_id=row["order_id"],
                customer=row["customer"],
                product_model=row["product_model"],
                order_qty=row["order_qty"],
                finished_qty=row["finished_qty"],
                due_date=row["due_date"],
                daily_capacity=row["daily_capacity"],
                inventory_qty=row["inventory_qty"],
                status=row["status"],
                priority=row["priority"],
                risk_level=rr.risk_level,
                risk_score=rr.risk_score,
                risk_reasons_json=rr.reasons,
                calc_detail_json=rr.detail,
                upload_record_id=upload_record_id,
            )
        )


@router.post(
    "/uploads",
    response_model=UploadResult,
    responses={
        409: {
            "description": "勾选「拒绝重复上传」且文件内订单号均已存在时，拒绝写入并返回 detail 说明。",
            "content": {
                "application/json": {
                    "example": {"detail": "本次上传已取消：…"},
                }
            },
        }
    },
)
async def upload_orders(
    db: Session = Depends(get_db),
    file: UploadFile = File(...),
    uploader: str | None = Form(default=None),
    reject_if_all_duplicate: str | None = Form(default=None),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名无效")
    uploader = (uploader or "").strip() or None
    reject_dup = reject_if_all_duplicate in ("1", "true", "on", "yes", "True")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="文件为空")

    rec = UploadRecord(
        filename=file.filename,
        uploader=uploader,
        status="parsing",
        success_rows=0,
        fail_rows=0,
    )
    db.add(rec)
    db.flush()

    try:
        df = dataframe_from_upload(file.filename, content)
        raw_rows = rows_from_dataframe(df)
    except Exception as e:
        rec.status = "failed"
        rec.error_message = str(e)
        db.commit()
        return UploadResult(
            upload_id=rec.id,
            filename=rec.filename,
            uploader=rec.uploader,
            status=rec.status,
            success_rows=0,
            fail_rows=0,
            error_message=str(e),
            existing_order_hints=[],
        )

    file_order_ids = _order_ids_from_raw_rows(raw_rows)
    existing_hints = _collect_existing_order_hints(db, file_order_ids)

    if (
        reject_dup
        and file_order_ids
        and len(existing_hints) == len(file_order_ids)
    ):
        msg = _format_duplicate_reject_message(existing_hints)
        rec.status = "failed"
        rec.error_message = msg
        rec.success_rows = 0
        rec.fail_rows = 0
        db.commit()
        raise HTTPException(status_code=409, detail=msg)

    success = 0
    fails = 0
    last_err: str | None = None
    for raw in raw_rows:
        try:
            with db.begin_nested():
                row = validate_and_cast_row(raw)
                _upsert_order(db, row, rec.id)
            success += 1
        except Exception as e:
            fails += 1
            last_err = str(e)

    rec.success_rows = success
    rec.fail_rows = fails
    if success == 0:
        rec.status = "failed"
        rec.error_message = last_err or "无有效行"
    else:
        rec.status = "success"
        if fails and last_err:
            rec.error_message = f"部分行失败，示例错误：{last_err}"
        elif fails:
            rec.error_message = "部分行校验失败"
        else:
            rec.error_message = None
    db.commit()
    db.refresh(rec)

    return UploadResult(
        upload_id=rec.id,
        filename=rec.filename,
        uploader=rec.uploader,
        status=rec.status,
        success_rows=success,
        fail_rows=fails,
        error_message=rec.error_message,
        existing_order_hints=existing_hints,
    )
