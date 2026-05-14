from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    customer: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    product_model: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    order_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    finished_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    daily_capacity: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False)
    inventory_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(16), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    risk_score: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    risk_reasons_json: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)
    calc_detail_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    upload_record_id: Mapped[int | None] = mapped_column(
        ForeignKey("upload_records.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    upload_record: Mapped["UploadRecord | None"] = relationship(
        "UploadRecord", back_populates="orders"
    )
