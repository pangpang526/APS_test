from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models.order import Order
from app.schemas.order import AiSummaryResponse

logger = logging.getLogger(__name__)
router = APIRouter()

# 智谱等返回 HTTP 429（访问量过大）时的重试：首次 + 若干次退避，减轻瞬时拥挤
_LLM_429_MAX_ATTEMPTS = 4


def _format_llm_error(exc: BaseException) -> str:
    """供接口与日志使用的人类可读摘要（避免泄露密钥）。"""
    if isinstance(exc, httpx.HTTPStatusError):
        r = exc.response
        parts = [f"HTTP {r.status_code}"]
        try:
            data = r.json()
            if isinstance(data, dict):
                err = data.get("error")
                if isinstance(err, dict) and err.get("message"):
                    parts.append(str(err["message"])[:400])
                elif isinstance(err, str):
                    parts.append(err[:400])
                elif data.get("msg"):
                    parts.append(str(data["msg"])[:400])
                elif data.get("message"):
                    parts.append(str(data["message"])[:400])
        except Exception:
            txt = (r.text or "").strip()[:300]
            if txt:
                parts.append(f"响应片段：{txt}")
        return "；".join(parts)
    if isinstance(exc, httpx.TimeoutException):
        return "请求超时（超过 60s 或服务端未及时响应）"
    if isinstance(exc, httpx.ConnectError):
        return f"无法连接上游：{exc}"[:400]
    if isinstance(exc, httpx.RequestError):
        return f"请求异常：{exc}"[:400]
    return f"{type(exc).__name__}：{exc}"[:500]


def _mock_llm(order: Order) -> tuple[str, str, dict[str, Any]]:
    cited = {
        "order_id": order.order_id,
        "customer": order.customer,
        "product_model": order.product_model,
        "order_qty": order.order_qty,
        "finished_qty": order.finished_qty,
        "inventory_qty": order.inventory_qty,
        "due_date": order.due_date.isoformat(),
        "daily_capacity": float(order.daily_capacity),
        "status": order.status,
        "priority": order.priority,
        "risk_level": order.risk_level,
        "risk_score": float(order.risk_score),
        "calc_detail": order.calc_detail_json or {},
        "risk_reasons": order.risk_reasons_json or [],
    }
    summary = (
        f"【Mock LLM】订单 {order.order_id} 当前系统风险等级为「{order.risk_level}」。"
        f"结论仅基于上方 cited_fields 中的结构化字段，不对缺失字段臆测。"
    )
    email = (
        f"主题：订单 {order.order_id} 交期风险提示\n\n"
        f"{order.customer} 您好，\n\n"
        f"系统识别到订单 {order.order_id}（{order.product_model}）风险等级为 {order.risk_level}。\n"
        f"主要依据字段：交期 {order.due_date}、状态 {order.status}、"
        f"产能压力相关指标见 calc_detail.capacity_pressure。\n\n"
        f"建议与计划同事确认排产与物料，本邮件为草稿，发送前请人工复核。\n"
    )
    return summary, email, cited


async def _call_openai(order: Order) -> tuple[str, str, dict[str, Any]]:
    settings = get_settings()
    cited = {
        "order_id": order.order_id,
        "customer": order.customer,
        "product_model": order.product_model,
        "order_qty": order.order_qty,
        "finished_qty": order.finished_qty,
        "inventory_qty": order.inventory_qty,
        "due_date": order.due_date.isoformat(),
        "daily_capacity": float(order.daily_capacity),
        "status": order.status,
        "priority": order.priority,
        "risk_level": order.risk_level,
        "risk_score": float(order.risk_score),
        "calc_detail": order.calc_detail_json or {},
        "risk_reasons": order.risk_reasons_json or [],
    }
    system = (
        "你是制造企业订单交期分析助手。只能根据用户提供的 JSON 数据总结风险，"
        "不得编造未出现的字段或数值。输出两段：SUMMARY 与 EMAIL，用 --- 分隔。"
    )
    user = json.dumps({"cited_fields": cited}, ensure_ascii=False)
    url = settings.openai_base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {settings.openai_api_key}"}
    payload: dict[str, Any] = {
        "model": settings.openai_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.2,
    }
    base = (settings.openai_base_url or "").lower()
    model_lower = (settings.openai_model or "").lower()
    is_zhipu = "bigmodel.cn" in base
    # 智谱文档中带 thinking / 大 max_tokens 的文本模型（glm-5.x、glm-4.7-flash 等）
    zhipu_thinking_style = is_zhipu and (
        "glm-5" in model_lower or "glm-4.7" in model_lower
    )
    if zhipu_thinking_style:
        if settings.openai_thinking_enabled:
            payload["thinking"] = {"type": "enabled"}
        mt = settings.openai_max_tokens
        payload["max_tokens"] = mt if mt is not None else 65536
    elif settings.openai_max_tokens is not None:
        payload["max_tokens"] = settings.openai_max_tokens
    async with httpx.AsyncClient(timeout=60.0) as client:
        data: dict[str, Any] | None = None
        for attempt in range(_LLM_429_MAX_ATTEMPTS):
            if attempt:
                await asyncio.sleep(min(2.0 * (2 ** (attempt - 1)), 16.0))
            r = await client.post(url, headers=headers, json=payload)
            if r.status_code == 429 and attempt < _LLM_429_MAX_ATTEMPTS - 1:
                logger.warning(
                    "LLM HTTP 429，%s/%s 次尝试后重试",
                    attempt + 1,
                    _LLM_429_MAX_ATTEMPTS,
                )
                continue
            r.raise_for_status()
            data = r.json()
            break
        if data is None:
            raise RuntimeError("LLM 请求在重试后仍无有效响应")
        choices = data.get("choices") or []
        if not choices:
            raise ValueError("OpenAI 响应缺少 choices 字段")
        msg = choices[0].get("message") or {}
        text = msg.get("content")
        if not isinstance(text, str) or not text.strip():
            # 智谱思考模式等可能仅填充 reasoning_content
            rc = msg.get("reasoning_content")
            if isinstance(rc, str) and rc.strip():
                text = rc
        if not isinstance(text, str) or not text.strip():
            raise ValueError("OpenAI 响应缺少有效文本内容")
    if "---" in text:
        summary, email = text.split("---", 1)
    else:
        summary, email = text, ""
    return summary.strip(), email.strip(), cited


@router.post("/ai/risk-summary/{order_id}", response_model=AiSummaryResponse)
async def ai_risk_summary(order_id: str, db: Session = Depends(get_db)):
    order = db.scalar(select(Order).where(Order.order_id == order_id))
    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")
    if order.risk_level != "高":
        raise HTTPException(status_code=400, detail="仅对高风险订单生成摘要（可调整业务规则）")

    settings = get_settings()
    guard = (
        "防幻觉策略：服务端只把数据库中的结构化字段注入 cited_fields；"
        "提示词要求模型不得引用未提供字段。企业内网部署时可替换为内网网关与审计日志。"
    )
    if (settings.openai_api_key or "").strip():
        try:
            summary, email, cited = await _call_openai(order)
            return AiSummaryResponse(
                mode="openai",
                summary=summary,
                email_draft=email,
                cited_fields=cited,
                guard_note=guard,
            )
        except Exception as e:
            err_summary = _format_llm_error(e)
            logger.warning(
                "LLM chat/completions failed order_id=%s: %s",
                order.order_id,
                err_summary,
                exc_info=True,
            )
            summary, email, cited = _mock_llm(order)
            return AiSummaryResponse(
                mode="mock_fallback",
                summary=summary + "（线上模型调用失败，已回退 Mock）",
                email_draft=email,
                cited_fields=cited,
                guard_note=guard,
                provider_error=err_summary,
            )

    summary, email, cited = _mock_llm(order)
    return AiSummaryResponse(
        mode="mock",
        summary=summary,
        email_draft=email,
        cited_fields=cited,
        guard_note=guard,
    )
