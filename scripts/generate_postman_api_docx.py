"""生成《后端接口 Postman 自测手册》Word 文档。运行: python scripts/generate_postman_api_docx.py"""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt
from docx.text.paragraph import Paragraph


def _set_cell_shading(cell, fill: str) -> None:
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = tcPr.find(qn("w:shd"))
    if shd is None:
        from docx.oxml import OxmlElement

        shd = OxmlElement("w:shd")
        tcPr.append(shd)
    shd.set(qn("w:fill"), fill)


def _mono(p: Paragraph, text: str, size: int = 9) -> None:
    run = p.add_run(text)
    run.font.name = "Courier New"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Courier New")
    run.font.size = Pt(size)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    out = root / "docs" / "订单交期系统_后端接口_Postman自测手册.docx"
    out.parent.mkdir(parents=True, exist_ok=True)

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "宋体"
    style._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    style.font.size = Pt(11)

    doc.add_heading("订单交期风险预警与分析系统 — 后端接口 Postman 自测手册", 0)
    p = doc.add_paragraph()
    p.add_run("版本：与代码库 FastAPI 路由一致。").bold = False
    doc.add_paragraph("说明：在 Postman 中建议建立环境变量 baseUrl = http://127.0.0.1:8000（按实际部署修改）。下文路径均以 {{baseUrl}} 为前缀。")

    doc.add_heading("一、快速导入 OpenAPI（可选）", level=1)
    doc.add_paragraph(
        "服务启动后，浏览器打开 {{baseUrl}}/openapi.json 保存为文件；在 Postman 选择 Import → 上传该 JSON，可自动生成大部分请求。"
        "下列文档补充了业务含义与表单/文件等 Postman 操作要点。"
    )

    doc.add_heading("二、接口一览", level=1)
    table = doc.add_table(rows=1, cols=4)
    hdr = table.rows[0].cells
    hdr[0].text = "方法"
    hdr[1].text = "路径"
    hdr[2].text = "功能摘要"
    hdr[3].text = "鉴权"
    for c in hdr:
        _set_cell_shading(c, "D9E2F3")
    rows = [
        ("GET", "/api/health", "存活探测", "无"),
        ("GET", "/api/stats", "统计看板（订单总数、高风险数、7日内未完成交期数、风险分布）", "无"),
        ("GET", "/api/upload-records", "上传记录分页列表", "无"),
        ("GET", "/api/orders", "订单分页与多条件筛选", "无"),
        ("GET", "/api/orders/{order_id}", "单条订单详情", "无"),
        ("POST", "/api/orders/{order_id}/recalculate", "按当前字段重算风险并写库", "无"),
        ("POST", "/api/uploads", "上传 CSV/XLSX 解析入库", "无"),
        ("POST", "/api/ai/risk-summary/{order_id}", "高风险订单 AI 摘要与邮件草稿", "无"),
        ("GET", "/api/sample-orders.csv", "下载样例 CSV（联调上传）", "无"),
        ("GET", "/docs", "Swagger UI", "无"),
        ("GET", "/", "前端首页 HTML", "无"),
    ]
    for method, path, desc, auth in rows:
        row = table.add_row().cells
        row[0].text = method
        row[1].text = path
        row[2].text = desc
        row[3].text = auth

    doc.add_page_break()

    def section(
        title: str,
        method: str,
        path: str,
        purpose: list[str],
        postman_steps: list[str],
        example: str,
        extra: str | None = None,
    ) -> None:
        doc.add_heading(title, level=1)
        doc.add_heading("接口类型与路径", level=2)
        _mono(doc.add_paragraph(), f"{method}  {path}")
        doc.add_heading("功能说明", level=2)
        for line in purpose:
            doc.add_paragraph(line, style="List Bullet")
        doc.add_heading("Postman 配置要点", level=2)
        for line in postman_steps:
            doc.add_paragraph(line, style="List Number")
        doc.add_heading("测试样例（可直接对照填写）", level=2)
        _mono(doc.add_paragraph(), example.strip("\n"))
        if extra:
            doc.add_heading("补充说明", level=2)
            doc.add_paragraph(extra)

    section(
        "1. 健康检查 GET /api/health",
        "GET",
        "{{baseUrl}}/api/health",
        [
            "判断后端进程是否可用；不访问数据库。",
            "返回 JSON：status 为 healthy 即表示服务正常。",
        ],
        [
            "Method 选 GET，URL 填 {{baseUrl}}/api/health。",
            "无需 Headers、Body。",
        ],
        """GET {{baseUrl}}/api/health

期望响应（示例）：
{"status":"healthy"}""",
    )

    section(
        "2. 统计看板 GET /api/stats",
        "GET",
        "{{baseUrl}}/api/stats",
        [
            "从数据库聚合：订单总数、高风险订单数、今日起 7 天内交期且状态非「已完成」的订单数。",
            "按风险等级分组统计数量（risk_distribution）。",
        ],
        [
            "Method 选 GET，URL 填 {{baseUrl}}/api/stats。",
            "无需 Query、Body。",
        ],
        """GET {{baseUrl}}/api/stats

期望字段：total_orders, high_risk_orders, due_within_7_days_open, risk_distribution""",
    )

    section(
        "3. 上传记录列表 GET /api/upload-records",
        "GET",
        "{{baseUrl}}/api/upload-records",
        [
            "分页返回历史上传批次：文件名、上传人、时间、解析状态、成功/失败条数、错误信息等。",
            "按创建时间倒序。",
        ],
        [
            "Method 选 GET；Params 中添加 page（默认 1）、page_size（默认 15，最大 100）。",
        ],
        """GET {{baseUrl}}/api/upload-records?page=1&page_size=15""",
    )

    section(
        "4. 订单列表 GET /api/orders",
        "GET",
        "{{baseUrl}}/api/orders",
        [
            "支持筛选：客户、型号、交期起止、风险等级、状态；均模糊/精确按代码实现（客户/型号为包含匹配）。",
            "分页：page、page_size（默认 20，最大 200）；按交期升序。",
        ],
        [
            "Method 选 GET；在 Params 中按需添加：customer, product_model, due_from, due_to, risk_level, status, page, page_size。",
            "日期格式：YYYY-MM-DD（与 ISO 日期一致）。",
        ],
        """GET {{baseUrl}}/api/orders?page=1&page_size=10

示例（按客户模糊查）：
GET {{baseUrl}}/api/orders?customer=华南&page=1&page_size=10

示例（高风险）：
GET {{baseUrl}}/api/orders?risk_level=高&page=1&page_size=10""",
        "risk_level 取值示例：低、中、高；status：未完成、生产中、已完成。",
    )

    section(
        "5. 订单详情 GET /api/orders/{order_id}",
        "GET",
        "{{baseUrl}}/api/orders/{{order_id}}",
        [
            "返回单条订单全量字段（含风险分、原因 JSON、计算明细 JSON、关联 upload_record_id 等）。",
            "order_id 为业务订单号字符串（非表主键 id）。",
        ],
        [
            "Method 选 GET；将路径变量 order_id 替换为库中存在的订单号，例如 SO20260511001。",
        ],
        """GET {{baseUrl}}/api/orders/SO20260511001

不存在时：HTTP 404，detail 为「订单不存在」。""",
    )

    section(
        "6. 重新计算风险 POST /api/orders/{order_id}/recalculate",
        "POST",
        "{{baseUrl}}/api/orders/{{order_id}}/recalculate",
        [
            "根据当前库中该订单的产能、数量、交期、库存等字段重新执行风险算法。",
            "写回 risk_level、risk_score、risk_reasons_json、calc_detail_json，并返回最新 OrderDetail。",
        ],
        [
            "Method 选 POST；URL 中替换 order_id；Body 选 none。",
            "Content-Type 无需 JSON。",
        ],
        """POST {{baseUrl}}/api/orders/SO20260511001/recalculate

期望：HTTP 200，响应体为订单详情 JSON。""",
    )

    section(
        "7. 文件上传 POST /api/uploads",
        "POST",
        "{{baseUrl}}/api/uploads",
        [
            "接收 multipart/form-data：文件字段名必须为 file，类型 .csv 或 .xlsx。",
            "可选表单字段 uploader（上传人）；reject_if_all_duplicate 传 1/true/on/yes 表示「文件内订单号若均已存在则整单拒绝（HTTP 409）」。",
            "解析成功后按行 upsert 订单并计算风险，写入 upload_records。",
        ],
        [
            "Postman：Body 选 form-data。",
            "键 file：类型选 File，选择本地 CSV/XLSX。",
            "键 uploader：类型 Text，可填「测试员」。",
            "键 reject_if_all_duplicate：类型 Text，填 1 表示拒绝全重复；不填或 0 表示允许覆盖更新。",
        ],
        """POST {{baseUrl}}/api/uploads
Content-Type: multipart/form-data; boundary=----...

表单字段：
  file: (binary)  选择 sample_orders.csv 或自备文件
  uploader: 测试员
  reject_if_all_duplicate: 1   （可选，用于验证 409 场景）

成功：HTTP 200，JSON 含 upload_id、success_rows、fail_rows 等。
全重复且勾选拒绝：HTTP 409，detail 为多行中文说明。""",
        "可先 GET /api/sample-orders.csv 保存样例文件再上传。",
    )

    section(
        "8. AI 风险摘要 POST /api/ai/risk-summary/{order_id}",
        "POST",
        "{{baseUrl}}/api/ai/risk-summary/{{order_id}}",
        [
            "仅当该订单 risk_level 为「高」时允许调用；否则 HTTP 400。",
            "若配置了上游大模型 Key：调用 OpenAI 兼容 Chat Completions，返回 summary、email_draft、cited_fields、mode=openai。",
            "失败或未配置 Key：返回 Mock 或 mock_fallback，可能含 provider_error 便于排查。",
        ],
        [
            "Method 选 POST；路径中的 order_id 替换为「高风险」订单号。",
            "无需 Body；需服务端 .env 配置 OPENAI_API_KEY 等（见项目 .env.example）。",
        ],
        """POST {{baseUrl}}/api/ai/risk-summary/SO20260511001

前置：该订单 risk_level 必须为「高」。可先 GET /api/orders?risk_level=高 取一条 order_id。

成功（在线模型）示例字段：
  mode, summary, email_draft, cited_fields, guard_note, provider_error(null)

失败回退示例：
  mode = mock_fallback
  provider_error 含 HTTP 状态或上游错误摘要""",
        "若遇 HTTP 429，为上游限流，稍后重试；项目内已对 429 做有限退避重试。",
    )

    section(
        "9. 样例 CSV 下载 GET /api/sample-orders.csv",
        "GET",
        "{{baseUrl}}/api/sample-orders.csv",
        [
            "返回仓库内置样例 CSV 文件流，便于 Postman 另存后作为 /api/uploads 的测试文件。",
        ],
        [
            "Method 选 GET；Send and Download 保存文件。",
        ],
        """GET {{baseUrl}}/api/sample-orders.csv""",
    )

    section(
        "10. Swagger GET /docs",
        "GET",
        "{{baseUrl}}/docs",
        [
            "浏览器交互式文档，可在线试调所有 API（除 multipart 外多数与 Postman 等价）。",
        ],
        [
            "直接在浏览器打开即可，一般不在 Postman 中测。",
        ],
        """GET {{baseUrl}}/docs""",
    )

    section(
        "11. 前端首页 GET /",
        "GET",
        "{{baseUrl}}/",
        [
            "返回静态页面 index.html，非 JSON API。",
        ],
        [
            "Postman 中可查看 HTML 文本；日常建议浏览器访问。",
        ],
        """GET {{baseUrl}}/""",
    )

    doc.add_heading("三、常见 HTTP 状态小结", level=1)
    for line in [
        "200：成功。",
        "400：参数或业务规则不满足（如 AI 接口订单非高风险、上传文件为空等）。",
        "404：资源不存在（订单号不存在）。",
        "409：上传拒绝全重复（reject_if_all_duplicate 生效且文件内订单均已存在）。",
        "422：FastAPI 对 Query/Path 校验失败（类型或范围错误）。",
    ]:
        doc.add_paragraph(line, style="List Bullet")

    doc.add_heading("四、环境与依赖", level=1)
    doc.add_paragraph(
        "本地需启动 MySQL 并配置 DATABASE_URL；启动命令示例：在项目根目录执行 python -m app.main 或 uvicorn app.main:app --reload。"
        "大模型相关变量见 .env.example。"
    )

    doc.save(out)
    print(f"已生成: {out}")


if __name__ == "__main__":
    main()
