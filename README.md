# 订单交期风险预警与分析系统

面向「智能化部 AI 应用全栈工程师」实战题的可运行原型：FastAPI + MySQL（库名 `xinjing`）+ 静态前端。

## 技术选型

- 后端：FastAPI、SQLAlchemy 2.x、pandas/openpyxl（CSV/XLSX）、httpx（可选调用 OpenAI 兼容接口）
- 数据库：MySQL 8（本地），初始化脚本见 `sql/init_xinjing.sql`
- 前端：原生 HTML/CSS/JS，由 FastAPI 托管于 `/` 与 `/static`

## 本地准备

### 1. 创建数据库与表

```bash
mysql -u root -p < /Users/macbook/projects/xianjin/sql/init_xinjing.sql
```

脚本会创建库 **`xinjing`** 以及表 `upload_records`、`orders`。

### 2. 配置连接（不要提交真实密码）

```bash
cp .env.example .env
# 编辑 .env，设置 DATABASE_URL，例如：
# DATABASE_URL=mysql+pymysql://root:你的密码@127.0.0.1:3306/xinjing?charset=utf8mb4
# 若密码含 @ 等特殊字符，请进行 URL 编码（如 @ → %40）。
```

### 3. Conda 环境（示例名 `xinjin`）

```bash
conda env create -f environment.yml
conda activate xinjin
cd /Users/macbook/projects/xianjin
pip install -r requirements.txt
```

### 4. 启动

```bash
cd /Users/macbook/projects/xianjin
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

浏览器打开 `http://127.0.0.1:8000/`（单页后台），Swagger：`http://127.0.0.1:8000/docs` 。

### 前端功能（`static/`）

- **顶栏**：下载样例 CSV（`/api/sample-orders.csv`）、打开 API 文档、刷新看板、订单列表与上传记录。
- **上传**：选择 CSV/XLSX；可选上传人；**「拒绝重复上传」**勾选后，若文件内订单号均已存在则拒绝上传并展示中文原因（含历史上传时间、上传人、文件名）；不勾选则按题目覆盖更新；失败时多行说明（含 404 排查提示）。
- **上传记录**：表格展示文件名、上传人、上传时间、解析状态、成功/失败条数、备注；支持分页。
- **看板**：总订单、高风险订单数、未来 7 天待交（未完成）、低/中/高数量分布。
- **筛选与列表**：按客户、型号、交期、风险、状态过滤；分页；**整行底色**区分风险等级；点击行或「详情」打开下方详情区。
- **详情**：风险原因（列表）、计算过程（关键指标表格）；支持「重新计算风险」。
- **AI**：对高风险订单生成摘要，页面分块展示「摘要 / 邮件草稿 / 引用字段 / 说明」。

静态资源路径：`/` → `index.html`，`/static/*` → 样式与脚本。

测试数据：`data/sample_orders.csv` 。

## 风险算法（可解释）

对每条订单在入库/重算时计算：

- `remaining_qty = max(order_qty - finished_qty - inventory_qty, 0)`
- `remaining_days = due_date - today`（按自然日）
- `required_daily_output = remaining_qty / max(remaining_days, 1)`
- `capacity_pressure = required_daily_output / daily_capacity`
- **分级**：`capacity_pressure <= 0.8` → 低；`0.8 < capacity_pressure <= 1.0` → 中；`capacity_pressure > 1.0` **或** `remaining_days <= 2` 且状态不是「已完成」→ 高。
- **已完成订单**：默认风险等级记为「低」，并在原因中说明（仍保留计算明细便于审计）。
- **优先级**：在 `calc_detail_json` 中记录对压力的微调系数，用于解释说明，不改变题目给定的主分级阈值逻辑。

## 主要接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/uploads` | multipart：`uploader` 可选；表单勾选 `reject_if_all_duplicate` 时，若文件内订单号**均已**在库中存在则 **HTTP 409** 拒绝写入，并在 `detail` 中用中文列出历史上传时间、上传人、文件名；不勾选时按题目要求覆盖更新，并在成功响应中附带 `existing_order_hints` 提示 |
| GET | `/api/upload-records` | 分页查询上传记录：文件名、上传人、上传时间、解析状态、成功/失败条数、备注 |
| GET | `/api/orders` | 分页列表，支持客户/型号/交期区间/风险/状态筛选 |
| GET | `/api/orders/{order_id}` | 详情：风险原因 + 计算过程 JSON |
| POST | `/api/orders/{order_id}/recalculate` | 按当前库中字段重算风险 |
| GET | `/api/stats` | 总订单、高风险数、未来 7 天待交（未完成）、风险分布 |
| POST | `/api/ai/risk-summary/{order_id}` | 高风险订单：配置了 `OPENAI_API_KEY` 时走 **OpenAI 兼容协议**（可接智谱 BigModel、OpenAI 等）；否则 **Mock**；见 `.env.example` |

## 大文件 / 异步解析思路（简述）

- 上传只做落盘与任务入队（Redis/RQ、Celery、Sidekiq 等），返回 `task_id`。
- Worker 分块读取（pandas `chunksize`）、行级 savepoint，聚合成功/失败计数。
- 前端轮询任务状态或 WebSocket 推送进度；失败行可下载错误报告 CSV。

## Docker（可选）

```bash
docker compose up -d
```

`docker-compose.yml` 会启动 MySQL 并自动执行 `sql/init_xinjing.sql`（首次初始化数据目录时）。应用容器未默认打包，可在本机 `conda activate` 后直连该 MySQL。

## 安全与合规

- 数据库账号、API Key **仅通过环境变量**注入，仓库内提供 `.env.example`。
- 内网部署建议：网关鉴权、最小权限数据库账号、敏感字段脱敏、操作审计日志。

## AI 编程工具使用说明（题目要求）

本项目在 Cursor 中由 AI 辅助完成需求拆解、表结构设计、接口与前端骨架、风险算法实现及文档整理；业务规则与公式以 PDF 题目为准，关键计算逻辑集中在 `app/services/risk.py` 便于人工复核与面试讲解。
