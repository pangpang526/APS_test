#!/usr/bin/env bash
# 联调自检：默认探测 http://127.0.0.1:8000 下各接口是否可达（需后端已启动）。
# 用法: ./scripts/smoke_api.sh [BASE_URL]
set -euo pipefail
BASE="${1:-http://127.0.0.1:8000}"
BASE="${BASE%/}"

code() {
  curl -sS -o /dev/null -w "%{http_code}" "$@"
}

echo "BASE=$BASE"

for path in "/" "/api/health" "/api/stats" "/api/orders?page=1&page_size=1" "/api/upload-records?page=1&page_size=1" "/api/sample-orders.csv" "/static/app.js" "/docs"; do
  c=$(code "${BASE}${path}" || true)
  echo "$c  GET $path"
done

TMP="$(mktemp -t upload_smoke.XXXXXX.csv)"
trap 'rm -f "$TMP"' EXIT
printf '%s\n' 'order_id,customer,product_model,order_qty,finished_qty,due_date,daily_capacity,inventory_qty,status,priority' 'SMOKE_API_001,X,C,1,0,2099-12-31,1,0,生产中,普通' >"$TMP"
uc=$(curl -sS -o /dev/null -w "%{http_code}" -X POST "${BASE}/api/uploads" -F "file=@${TMP};type=text/csv" -F "uploader=smoke_api" || true)
echo "$uc  POST /api/uploads (minimal csv)"

echo "完成。期望上传记录为 2xx；若 /api/upload-records 为 404，多为旧版 uvicorn 未重启。"
