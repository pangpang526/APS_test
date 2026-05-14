from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.order import Order
from app.schemas.order import StatsResponse

router = APIRouter()


@router.get("/stats", response_model=StatsResponse)
def stats(db: Session = Depends(get_db)):
    today = date.today()
    end = today + timedelta(days=7)

    total_orders = int(db.scalar(select(func.count()).select_from(Order)) or 0)
    high_risk_orders = int(
        db.scalar(
            select(func.count()).select_from(Order).where(Order.risk_level == "高")
        )
        or 0
    )
    due_within_7_days_open = int(
        db.scalar(
            select(func.count())
            .select_from(Order)
            .where(Order.due_date >= today, Order.due_date <= end, Order.status != "已完成")
        )
        or 0
    )

    rows = db.execute(
        select(Order.risk_level, func.count()).group_by(Order.risk_level)
    ).all()
    dist = {str(r[0]): int(r[1]) for r in rows}

    return StatsResponse(
        total_orders=total_orders,
        high_risk_orders=high_risk_orders,
        due_within_7_days_open=due_within_7_days_open,
        risk_distribution=dist,
    )
