from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class OrderListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: str
    customer: str
    product_model: str
    order_qty: int
    finished_qty: int
    due_date: date
    daily_capacity: Decimal
    inventory_qty: int
    status: str
    priority: str
    risk_level: str
    risk_score: Decimal
    created_at: datetime
    updated_at: datetime


class OrderDetail(OrderListItem):
    risk_reasons_json: list[Any] | None = None
    calc_detail_json: dict[str, Any] | None = None
    upload_record_id: int | None = None


class OrderListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[OrderListItem]


class StatsResponse(BaseModel):
    total_orders: int
    high_risk_orders: int
    due_within_7_days_open: int
    risk_distribution: dict[str, int] = Field(
        default_factory=dict,
        description="各风险等级数量",
    )


class UploadDuplicateHint(BaseModel):
    """文件中出现的订单号若在库中已存在，附带历史上传信息供提示。"""

    order_id: str
    uploaded_at: datetime | None = None
    uploader: str | None = None
    source_filename: str | None = None


class UploadResult(BaseModel):
    upload_id: int
    filename: str
    uploader: str | None = None
    status: str
    success_rows: int
    fail_rows: int
    error_message: str | None = None
    existing_order_hints: list[UploadDuplicateHint] = Field(
        default_factory=list,
        description="与本次文件重复的订单号及库中记录的上次上传信息；无重复则为空",
    )


class UploadRecordItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    uploader: str | None
    created_at: datetime
    updated_at: datetime
    status: str
    success_rows: int
    fail_rows: int
    error_message: str | None = None


class UploadRecordListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[UploadRecordItem]


class AiSummaryResponse(BaseModel):
    mode: str
    summary: str
    email_draft: str
    cited_fields: dict[str, Any]
    guard_note: str
    # 上游调用失败且回退 Mock 时返回，便于排查（不含 API Key）
    provider_error: str | None = Field(default=None)
