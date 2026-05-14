from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from typing import Any

import pandas as pd

REQUIRED_COLUMNS = [
    "order_id",
    "customer",
    "product_model",
    "order_qty",
    "finished_qty",
    "due_date",
    "daily_capacity",
    "inventory_qty",
    "status",
    "priority",
]

STATUS_VALUES = {"未完成", "生产中", "已完成"}
PRIORITY_VALUES = {"高", "中", "低"}


def _parse_due_date(val: Any) -> date:
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    if pd.isna(val):
        raise ValueError("交期为空")
    ts = pd.to_datetime(val, errors="coerce")
    if pd.isna(ts):
        raise ValueError(f"无法解析交期: {val!r}")
    return ts.date()


def _to_int(val: Any, field: str) -> int:
    if pd.isna(val):
        raise ValueError(f"{field} 为空")
    return int(val)


def _to_decimal(val: Any, field: str) -> Decimal:
    if pd.isna(val):
        raise ValueError(f"{field} 为空")
    return Decimal(str(val)).quantize(Decimal("0.0001"))


def dataframe_from_upload(filename: str, content: bytes) -> pd.DataFrame:
    lower = filename.lower()
    bio = BytesIO(content)
    if lower.endswith(".csv"):
        last_err: Exception | None = None
        for enc in ("utf-8-sig", "utf-8", "gbk"):
            try:
                bio.seek(0)
                return pd.read_csv(bio, encoding=enc)
            except Exception as e:
                last_err = e
                continue
        bio.seek(0)
        try:
            return pd.read_csv(bio, encoding="utf-8", encoding_errors="replace")
        except Exception as e:
            raise ValueError(f"CSV 无法解析（已尝试 UTF-8/GBK）：{last_err or e}") from last_err
    if lower.endswith(".xlsx"):
        bio.seek(0)
        return pd.read_excel(bio, engine="openpyxl")
    if lower.endswith(".xls"):
        raise ValueError("不支持旧版 .xls，请将文件另存为 .xlsx 后再上传。")
    raise ValueError("仅支持 .csv 或 .xlsx 文件")


def normalize_row(raw: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in raw.items():
        if k is None:
            continue
        key = str(k).strip()
        if not key:
            continue
        out[key] = v
    return out


def validate_and_cast_row(row: dict[str, Any]) -> dict[str, Any]:
    missing = [c for c in REQUIRED_COLUMNS if c not in row or pd.isna(row.get(c))]
    if missing:
        raise ValueError(f"缺少字段: {', '.join(missing)}")

    status = str(row["status"]).strip()
    priority = str(row["priority"]).strip()
    if status not in STATUS_VALUES:
        raise ValueError(f"订单状态非法: {status}，应为 {STATUS_VALUES}")
    if priority not in PRIORITY_VALUES:
        raise ValueError(f"优先级非法: {priority}，应为 {PRIORITY_VALUES}")

    order_id = str(row["order_id"]).strip()
    customer = str(row["customer"]).strip()
    product_model = str(row["product_model"]).strip()
    if not order_id or not customer or not product_model:
        raise ValueError("order_id / customer / product_model 不能为空字符串")

    order_qty = _to_int(row["order_qty"], "order_qty")
    finished_qty = _to_int(row["finished_qty"], "finished_qty")
    inventory_qty = _to_int(row["inventory_qty"], "inventory_qty")
    if order_qty < 0 or finished_qty < 0 or inventory_qty < 0:
        raise ValueError("数量字段不能为负数")
    if finished_qty > order_qty:
        raise ValueError("已完成数量不能大于订单数量")

    daily_capacity = _to_decimal(row["daily_capacity"], "daily_capacity")
    if daily_capacity <= 0:
        raise ValueError("日均产能必须大于 0")

    due_date = _parse_due_date(row["due_date"])

    return {
        "order_id": order_id,
        "customer": customer,
        "product_model": product_model,
        "order_qty": order_qty,
        "finished_qty": finished_qty,
        "due_date": due_date,
        "daily_capacity": daily_capacity,
        "inventory_qty": inventory_qty,
        "status": status,
        "priority": priority,
    }


def rows_from_dataframe(df: pd.DataFrame) -> list[dict[str, Any]]:
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    missing_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing_cols:
        raise ValueError(f"文件缺少列: {', '.join(missing_cols)}")
    rows: list[dict[str, Any]] = []
    for _, series in df.iterrows():
        rows.append(normalize_row(series.to_dict()))
    return rows
