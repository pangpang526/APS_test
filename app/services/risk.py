from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any


@dataclass
class RiskResult:
    risk_level: str
    risk_score: Decimal
    reasons: list[str]
    detail: dict[str, Any]


def compute_risk(
    *,
    order_qty: int,
    finished_qty: int,
    inventory_qty: int,
    due_date: date,
    daily_capacity: Decimal,
    status: str,
    priority: str,
    today: date | None = None,
) -> RiskResult:
    """可解释交期风险：遵循题目参考公式，并加入优先级微调说明。"""
    today = today or date.today()
    remaining_qty = max(order_qty - finished_qty - inventory_qty, 0)
    remaining_days = (due_date - today).days
    safe_days = max(remaining_days, 1)
    required_daily_output = Decimal(remaining_qty) / Decimal(safe_days)
    cap = max(daily_capacity, Decimal("0.0001"))
    capacity_pressure = (required_daily_output / cap).quantize(Decimal("0.00000001"))

    priority_factor = Decimal("0")
    if priority == "高":
        priority_factor = Decimal("0.05")
    elif priority == "低":
        priority_factor = Decimal("-0.02")

    adjusted_pressure = (capacity_pressure + priority_factor).quantize(Decimal("0.00000001"))

    reasons: list[str] = []
    if remaining_qty <= 0 and status == "已完成":
        reasons.append("订单已完成或剩余需求为 0，交付压力低。")
    elif remaining_qty <= 0:
        reasons.append("剩余需求量为 0（库存与在制可覆盖），主要关注收尾与发运。")

    if remaining_days < 0:
        reasons.append(f"交期已逾期 {abs(remaining_days)} 天。")
    elif remaining_days <= 2 and status != "已完成":
        reasons.append(f"剩余交期仅 {remaining_days} 天且订单未完成，存在紧急交付风险。")

    if capacity_pressure > Decimal("1.0"):
        reasons.append(
            f"产能压力系数 {float(capacity_pressure):.3f} 大于 1，"
            f"所需日产出 {float(required_daily_output):.2f} 高于日均产能 {float(daily_capacity):.2f}。"
        )
    elif capacity_pressure > Decimal("0.8"):
        reasons.append(
            f"产能压力系数 {float(capacity_pressure):.3f} 处于 0.8~1.0，产能偏紧。"
        )
    else:
        reasons.append(
            f"产能压力系数 {float(capacity_pressure):.3f} 低于 0.8，相对从容。"
        )

    if inventory_qty < remaining_qty and remaining_qty > 0:
        reasons.append("可用库存不足以覆盖全部剩余需求，仍需依赖在制/未来产出。")

    urgent_time = remaining_days <= 2 and status != "已完成"
    high_by_pressure = capacity_pressure > Decimal("1.0")

    if high_by_pressure or urgent_time:
        level = "高"
    elif Decimal("0.8") < capacity_pressure <= Decimal("1.0"):
        level = "中"
    else:
        level = "低"

    detail = {
        "today": today.isoformat(),
        "remaining_qty": remaining_qty,
        "remaining_days": remaining_days,
        "required_daily_output": float(required_daily_output),
        "daily_capacity": float(daily_capacity),
        "capacity_pressure": float(capacity_pressure),
        "priority": priority,
        "priority_factor": float(priority_factor),
        "adjusted_pressure": float(adjusted_pressure),
        "rules": {
            "low": "capacity_pressure <= 0.8，且不满足「剩余天数<=2 且未完成」",
            "mid": "0.8 < capacity_pressure <= 1.0，且不满足高风险条件",
            "high": "capacity_pressure > 1.0，或 remaining_days <= 2 且订单未完成（未完成/生产中）",
        },
    }

    score_for_store = capacity_pressure.quantize(Decimal("0.00000001"))
    if not reasons:
        reasons.append("按当前字段计算，无明显额外风险提示。")

    if status == "已完成":
        level = "低"
        reasons.insert(0, "订单状态为「已完成」，默认不作为高风险预警对象（下方仍保留计算过程供追溯）。")

    return RiskResult(
        risk_level=level,
        risk_score=score_for_store,
        reasons=reasons,
        detail=detail,
    )
