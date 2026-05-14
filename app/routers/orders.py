from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.order import Order
from app.schemas.order import OrderDetail, OrderListItem, OrderListResponse

router = APIRouter()


def _order_filters(
    customer: str | None,
    product_model: str | None,
    due_from: date | None,
    due_to: date | None,
    risk_level: str | None,
    status: str | None,
):
    parts: list = []
    if customer:
        parts.append(Order.customer.contains(customer.strip()))
    if product_model:
        parts.append(Order.product_model.contains(product_model.strip()))
    if due_from:
        parts.append(Order.due_date >= due_from)
    if due_to:
        parts.append(Order.due_date <= due_to)
    if risk_level:
        parts.append(Order.risk_level == risk_level.strip())
    if status:
        parts.append(Order.status == status.strip())
    return parts


@router.get("/orders", response_model=OrderListResponse)
def list_orders(
    db: Session = Depends(get_db),
    customer: str | None = None,
    product_model: str | None = None,
    due_from: date | None = None,
    due_to: date | None = None,
    risk_level: str | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
):
    parts = _order_filters(customer, product_model, due_from, due_to, risk_level, status)
    base = select(Order)
    if parts:
        base = base.where(*parts)

    count_q = select(func.count()).select_from(Order)
    if parts:
        count_q = count_q.where(*parts)
    total = int(db.scalar(count_q) or 0)

    stmt = base.order_by(Order.due_date.asc(), Order.id.asc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    rows = list(db.scalars(stmt).all())
    return OrderListResponse(
        total=total,
        page=page,
        page_size=page_size,
        items=[OrderListItem.model_validate(r) for r in rows],
    )


@router.get("/orders/{order_id}", response_model=OrderDetail)
def order_detail(order_id: str, db: Session = Depends(get_db)):
    row = db.scalar(select(Order).where(Order.order_id == order_id))
    if not row:
        raise HTTPException(status_code=404, detail="订单不存在")
    return OrderDetail.model_validate(row)


@router.post("/orders/{order_id}/recalculate", response_model=OrderDetail)
def recalculate_order(order_id: str, db: Session = Depends(get_db)):
    from app.services.risk import compute_risk

    row = db.scalar(select(Order).where(Order.order_id == order_id))
    if not row:
        raise HTTPException(status_code=404, detail="订单不存在")
    rr = compute_risk(
        order_qty=row.order_qty,
        finished_qty=row.finished_qty,
        inventory_qty=row.inventory_qty,
        due_date=row.due_date,
        daily_capacity=Decimal(row.daily_capacity),
        status=row.status,
        priority=row.priority,
    )
    row.risk_level = rr.risk_level
    row.risk_score = rr.risk_score
    row.risk_reasons_json = rr.reasons
    row.calc_detail_json = rr.detail
    db.add(row)
    db.commit()
    db.refresh(row)
    return OrderDetail.model_validate(row)
