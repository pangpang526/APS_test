const $ = (sel) => document.querySelector(sel);

/** 与 API 不同源时，在 index.html 的 meta[name="api-base"] 填写后端根地址，如 http://127.0.0.1:8000 */
function apiRoot() {
  const el = document.querySelector('meta[name="api-base"]');
  const v = el && el.getAttribute("content");
  return v && String(v).trim() ? String(v).trim().replace(/\/$/, "") : "";
}

function resolveApiUrl(path) {
  if (!path || String(path).startsWith("http")) return path;
  const root = apiRoot();
  const p = path.startsWith("/") ? path : `/${path}`;
  return root ? `${root}${p}` : path;
}

if (window.location.protocol === "file:") {
  const b = document.createElement("div");
  b.setAttribute("role", "alert");
  b.style.cssText =
    "background:#fee2e2;color:#991b1b;padding:16px;margin:0 0 16px;border-radius:8px;font-family:system-ui,sans-serif;line-height:1.65;";
  b.textContent =
    "当前为 file:// 打开页面，浏览器无法正确请求 /api 与 /static。请在项目根目录启动 uvicorn 后，用 http://127.0.0.1:8000/ 访问本系统。";
  const show = () => {
    document.body.insertBefore(b, document.body.firstChild);
  };
  if (document.readyState === "loading") {
    window.addEventListener("DOMContentLoaded", show);
  } else {
    show();
  }
}

let page = 1;
const pageSize = 10;
let uploadRecPage = 1;
const uploadRecPageSize = 10;
let uploadRecTotal = 0;
let currentOrderId = null;
let lastQuery = {};
let lastTotal = 0;

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function humanizeHttpError(status, rawBody, detailMsg) {
  const detail = String(detailMsg ?? "").trim();
  const raw = String(rawBody ?? "").trim();
  if (
    status === 404 &&
    (!detail || /^not found$/i.test(detail) || detail === "Not Found" || /not found/i.test(raw))
  ) {
    return "未找到接口（404）。请用浏览器打开后端提供的根地址（如 http://127.0.0.1:8000/），不要直接双击打开磁盘里的 HTML；确认后端已启动且端口正确。若刚拉取过新代码，请重启 uvicorn（旧进程可能缺少新路由）。";
  }
  if (status === 409 && detail) return detail;
  return detail || raw || `请求失败（HTTP ${status}）`;
}

async function api(path, opts = {}) {
  const url = resolveApiUrl(path);
  const res = await fetch(url, {
    headers: opts.body instanceof FormData ? {} : { "Content-Type": "application/json" },
    ...opts,
  });
  const text = await res.text();
  let data;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = text;
  }
  if (!res.ok) {
    let msg = text;
    if (data && data.detail !== undefined) {
      const d = data.detail;
      if (typeof d === "string") msg = d;
      else if (Array.isArray(d)) {
        msg = d
          .map((x) => {
            if (typeof x === "string") return x;
            if (x && typeof x === "object" && "msg" in x) {
              const loc = Array.isArray(x.loc) ? x.loc.filter(Boolean).join(".") : "";
              return loc ? `${loc}：${x.msg}` : String(x.msg);
            }
            return JSON.stringify(x);
          })
          .join("；");
      } else if (typeof d === "object" && d !== null && "message" in d) {
        msg = String(d.message);
      } else if (typeof d === "object") {
        msg = JSON.stringify(d);
      }
    }
    const detailForHumanize =
      typeof msg === "string"
        ? msg
        : typeof data?.detail === "string"
          ? data.detail
          : JSON.stringify(msg);
    msg = humanizeHttpError(res.status, text, detailForHumanize);
    throw new Error(msg);
  }
  return data;
}

function setLoadingStats(on) {
  $("#stats").innerHTML = on ? `<div class="empty">加载统计中…</div>` : "";
}

function updatePagerButtons() {
  const maxPage = Math.max(1, Math.ceil(lastTotal / pageSize) || 1);
  $("#prev-page").disabled = page <= 1;
  $("#next-page").disabled = page >= maxPage || lastTotal === 0;
}

async function loadStats() {
  setLoadingStats(true);
  const s = await api("/api/stats");
  setLoadingStats(false);
  const el = $("#stats");
  const dist = s.risk_distribution || {};
  el.innerHTML = `
    <div class="stat"><span class="muted">总订单</span><strong>${s.total_orders}</strong></div>
    <div class="stat"><span class="muted">高风险订单</span><strong>${s.high_risk_orders}</strong></div>
    <div class="stat"><span class="muted">未来7天待交（未完成）</span><strong>${s.due_within_7_days_open}</strong></div>
    <div class="stat"><span class="muted">风险分布（低/中/高）</span><strong>${dist["低"] || 0} / ${dist["中"] || 0} / ${dist["高"] || 0}</strong></div>
  `;
}

function riskClass(level) {
  return `risk-${level}`;
}

function rowRiskClass(level) {
  return `row-risk-${level}`;
}

async function loadOrders(extra = {}) {
  const cleaned = Object.fromEntries(
    Object.entries(extra).filter(
      ([, v]) => v !== undefined && v !== null && String(v).trim() !== ""
    )
  );
  lastQuery = { ...cleaned };
  const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  Object.entries(extra).forEach(([k, v]) => {
    if (v) params.set(k, v);
  });
  const data = await api(`/api/orders?${params.toString()}`);
  lastTotal = data.total;
  const maxPage = Math.max(1, Math.ceil(lastTotal / pageSize) || 1);
  if (page > maxPage) {
    page = maxPage;
    return loadOrders(extra);
  }
  $("#page-info").textContent = `第 ${data.page} / ${maxPage} 页 · 共 ${data.total} 条`;
  updatePagerButtons();
  const tbody = $("#order-rows");
  tbody.innerHTML = "";
  if (!data.items.length) {
    tbody.innerHTML = `<tr><td colspan="8" class="empty">暂无数据，可先上传 CSV/XLSX 或点击「下载样例 CSV」后上传。</td></tr>`;
    return;
  }
  for (const o of data.items) {
    const tr = document.createElement("tr");
    tr.className = rowRiskClass(o.risk_level);
    if (o.order_id === currentOrderId) tr.classList.add("row-selected");
    tr.innerHTML = `
      <td>${esc(o.order_id)}</td>
      <td>${esc(o.customer)}</td>
      <td>${esc(o.product_model)}</td>
      <td>${esc(o.due_date)}</td>
      <td>${esc(o.status)}</td>
      <td class="${riskClass(o.risk_level)}">${esc(o.risk_level)}</td>
      <td>${Number(o.risk_score).toFixed(4)}</td>
      <td><button type="button" class="secondary" data-id="${esc(o.order_id)}">详情</button></td>
    `;
    tr.addEventListener("click", (ev) => {
      if (ev.target.closest("button")) return;
      showDetail(o.order_id);
    });
    tbody.appendChild(tr);
  }
  tbody.querySelectorAll("button[data-id]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      showDetail(btn.getAttribute("data-id"));
    });
  });
}

function setMessage(el, className, lines) {
  const box = typeof el === "string" ? $(el) : el;
  if (!box) return;
  if (!lines || lines.length === 0) {
    box.className = "message-area is-empty";
    box.innerHTML = "";
    return;
  }
  const cls = ["message-area", className].filter(Boolean).join(" ");
  box.className = cls;
  box.innerHTML = (lines || []).map((t) => `<p>${esc(t)}</p>`).join("");
}

function formatUploadSummary(data) {
  const lines = [];
  lines.push(`文件「${data.filename}」处理结束。`);
  lines.push(`上传记录编号 #${data.upload_id}，可在下方「上传记录」表格中查看。`);
  if (data.uploader && String(data.uploader).trim()) {
    lines.push(`上传人：${String(data.uploader).trim()}（已保存）。`);
  } else {
    lines.push("上传人：未填写（记录中为空）。");
  }
  if (data.success_rows > 0) {
    lines.push(`已成功写入数据库 ${data.success_rows} 条订单。`);
  }
  if (data.fail_rows > 0) {
    lines.push(`另有 ${data.fail_rows} 条未写入（字段缺失、格式错误或业务规则不通过）。`);
  }
  if (data.error_message) {
    lines.push(`说明：${data.error_message}`);
  }
  const hints = data.existing_order_hints || [];
  if (hints.length > 0) {
    lines.push(
      "以下订单号在本次导入前已在库中存在（本次仍已按本文件内容覆盖更新，请在下方「上传记录」查看最新批次）："
    );
    for (const h of hints) {
      const who =
        h.uploader && String(h.uploader).trim()
          ? `「${String(h.uploader).trim()}」`
          : "（当时未记录上传人）";
      const when = h.uploaded_at ? formatDateTime(h.uploaded_at) : "（时间不详）";
      const fn =
        h.source_filename && String(h.source_filename).trim()
          ? `文件「${String(h.source_filename).trim()}」`
          : "（历史文件名不详）";
      lines.push(`  · 订单 ${h.order_id}：曾于 ${when} 由 ${who} 通过 ${fn} 写入系统。`);
    }
  }
  if (data.success_rows === 0 && data.fail_rows === 0) {
    lines.push("未解析到任何数据行，请检查表头是否与模板一致。");
  }
  let cls = "msg-success";
  if (data.success_rows === 0) cls = "msg-error";
  else if (data.fail_rows > 0) cls = "msg-warn";
  else if (hints.length > 0) cls = "msg-warn";
  return { cls, lines };
}

function uploadStatusLabel(status) {
  const m = {
    pending: "待处理",
    parsing: "解析中",
    success: "成功",
    failed: "失败",
  };
  return m[status] || status;
}

function uploadStatusClass(status) {
  if (status === "success") return "upload-st-ok";
  if (status === "failed") return "upload-st-err";
  return "upload-st-warn";
}

function formatDateTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return esc(iso);
  return esc(
    d.toLocaleString("zh-CN", {
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    })
  );
}

function truncateNote(s, maxLen) {
  if (s == null || s === "") return "—";
  const t = String(s);
  if (t.length <= maxLen) return esc(t);
  return `<span title="${esc(t)}">${esc(t.slice(0, maxLen))}…</span>`;
}

function updateUploadPagerButtons() {
  const maxPage = Math.max(1, Math.ceil(uploadRecTotal / uploadRecPageSize) || 1);
  $("#upload-prev-page").disabled = uploadRecPage <= 1;
  $("#upload-next-page").disabled = uploadRecPage >= maxPage || uploadRecTotal === 0;
}

async function loadUploadRecords() {
  const params = new URLSearchParams({
    page: String(uploadRecPage),
    page_size: String(uploadRecPageSize),
  });
  const data = await api(`/api/upload-records?${params.toString()}`);
  uploadRecTotal = data.total;
  const maxPage = Math.max(1, Math.ceil(uploadRecTotal / uploadRecPageSize) || 1);
  if (uploadRecPage > maxPage && maxPage >= 1) {
    uploadRecPage = maxPage;
    return loadUploadRecords();
  }
  $("#upload-page-info").textContent = `第 ${data.page} / ${maxPage} 页 · 共 ${data.total} 条`;
  updateUploadPagerButtons();
  const tbody = $("#upload-record-rows");
  tbody.innerHTML = "";
  if (!data.items.length) {
    tbody.innerHTML = `<tr><td colspan="8" class="empty">暂无上传记录。</td></tr>`;
    return;
  }
  for (const r of data.items) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${r.id}</td>
      <td>${esc(r.filename)}</td>
      <td>${r.uploader ? esc(r.uploader) : "—"}</td>
      <td>${formatDateTime(r.created_at)}</td>
      <td><span class="upload-st ${uploadStatusClass(r.status)}">${esc(uploadStatusLabel(r.status))}</span></td>
      <td>${r.success_rows}</td>
      <td>${r.fail_rows}</td>
      <td class="cell-note">${truncateNote(r.error_message, 36)}</td>
    `;
    tbody.appendChild(tr);
  }
}

function formatCalcDetail(d) {
  if (!d || typeof d !== "object") {
    return `<p class="muted">暂无计算明细。</p>`;
  }
  let rulesBlock = "";
  if (d.rules && typeof d.rules === "object") {
    const items = ["low", "mid", "high"]
      .map((k) => {
        const label = k === "low" ? "低" : k === "mid" ? "中" : "高";
        return `<li><strong>${label}风险</strong>：${esc(d.rules[k] || "—")}</li>`;
      })
      .join("");
    rulesBlock = `<dt>分级规则</dt><dd><ul>${items}</ul></dd>`;
  }
  const rows = [
    ["统计基准日", d.today],
    ["剩余需求量", d.remaining_qty],
    ["距离交期（天）", d.remaining_days],
    [
      "所需日均产出",
      d.required_daily_output != null ? Number(d.required_daily_output).toFixed(2) : "—",
    ],
    ["当前日均产能", d.daily_capacity != null ? Number(d.daily_capacity).toFixed(2) : "—"],
    [
      "产能压力系数",
      d.capacity_pressure != null ? Number(d.capacity_pressure).toFixed(4) : "—",
    ],
    ["优先级", d.priority],
  ];
  return (
    `<dl class="calc-dl">` +
    rows
      .map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v == null ? "—" : v)}</dd>`)
      .join("") +
    rulesBlock +
    `</dl>`
  );
}

function formatCitedTable(c) {
  if (!c || typeof c !== "object") {
    return `<p class="muted">无引用数据。</p>`;
  }
  let body = "";
  for (const [k, v] of Object.entries(c)) {
    if (k === "risk_reasons" && Array.isArray(v)) {
      body += `<tr><th>${esc(k)}</th><td><ul>${v.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></td></tr>`;
    } else if (k === "calc_detail" && v && typeof v === "object") {
      body += `<tr><th>${esc(k)}</th><td>${formatCalcDetail(v)}</td></tr>`;
    } else if (v && typeof v === "object") {
      body += `<tr><th>${esc(k)}</th><td>${formatCalcDetail(v)}</td></tr>`;
    } else {
      body += `<tr><th>${esc(k)}</th><td>${esc(v)}</td></tr>`;
    }
  }
  return `<div class="cited-kv"><table><tbody>${body}</tbody></table></div>`;
}

function renderAiPanel(r) {
  const modeLabel =
    r.mode === "openai"
      ? "在线大模型"
      : r.mode === "mock_fallback"
        ? "在线模型不可用，已自动改为本地模拟"
        : "本地模拟（未配置 API Key）";
  const panel = $("#ai-panel");
  panel.hidden = false;
  panel.innerHTML = `
    <div class="ai-block">
      <h4>分析摘要（${esc(modeLabel)}）</h4>
      <pre>${esc(r.summary)}</pre>
    </div>
    <div class="ai-block">
      <h4>沟通邮件草稿</h4>
      <pre>${esc(r.email_draft)}</pre>
    </div>
    <div class="ai-block">
      <h4>模型引用的订单字段（便于核对）</h4>
      ${formatCitedTable(r.cited_fields)}
    </div>
    <div class="ai-block">
      <h4>说明</h4>
      <p class="ai-note">${esc(r.guard_note)}</p>
    </div>
    ${r.provider_error ? `<div class="ai-block"><h4>上游接口诊断</h4><pre class="ai-provider-error">${esc(r.provider_error)}</pre></div>` : ""}
  `;
}

async function showDetail(orderId) {
  currentOrderId = orderId;
  $("#action-feedback").className = "message-area is-empty";
  $("#action-feedback").innerHTML = "";
  $("#detail").innerHTML = `<p class="empty">加载详情…</p>`;
  $("#detail-section").hidden = false;
  $("#ai-panel").hidden = true;
  $("#ai-panel").innerHTML = "";

  const o = await api(`/api/orders/${encodeURIComponent(orderId)}`);
  const detail = $("#detail");
  detail.innerHTML = `
    <p><strong>${esc(o.order_id)}</strong> ｜ ${esc(o.customer)} ｜ ${esc(o.product_model)}</p>
    <p>数量：${o.order_qty}，完成：${o.finished_qty}，库存：${o.inventory_qty}，产能/天：${esc(o.daily_capacity)}</p>
    <p>交期：<strong>${esc(o.due_date)}</strong>，状态：${esc(o.status)}，优先级：${esc(o.priority)}</p>
    <p>风险：<span class="${riskClass(o.risk_level)}">${esc(o.risk_level)}</span>，产能压力分：${Number(o.risk_score).toFixed(6)}</p>
    <h3>风险原因（可解释）</h3>
    <ul>${(o.risk_reasons_json || []).map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
    <h3>计算过程（关键指标）</h3>
    ${formatCalcDetail(o.calc_detail_json)}
  `;
  await loadOrders(lastQuery);
  $("#detail-section").scrollIntoView({ behavior: "smooth", block: "start" });
}

$("#upload-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  setMessage("#upload-result", "msg-info", ["正在上传并解析，请稍候…"]);
  try {
    const data = await api("/api/uploads", { method: "POST", body: fd });
    const { cls, lines } = formatUploadSummary(data);
    setMessage("#upload-result", cls, lines);
    page = 1;
    await loadStats();
    await loadOrders(Object.fromEntries(new FormData($("#filter-form")).entries()));
    uploadRecPage = 1;
    await loadUploadRecords();
  } catch (err) {
    const raw = String(err.message || err);
    const parts = raw.split(/\n+/).map((s) => s.trim()).filter(Boolean);
    const lines = ["上传失败。"].concat(parts.length ? parts : [raw]);
    setMessage("#upload-result", "msg-error", lines);
    uploadRecPage = 1;
    try {
      await loadUploadRecords();
    } catch (_) {
      /* ignore */
    }
  }
});

$("#filter-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  page = 1;
  const fd = new FormData(e.target);
  const q = Object.fromEntries(fd.entries());
  await loadOrders(q);
});

$("#prev-page").addEventListener("click", async () => {
  if (page > 1) {
    page -= 1;
    await loadOrders(lastQuery);
  }
});
$("#next-page").addEventListener("click", async () => {
  const maxPage = Math.max(1, Math.ceil(lastTotal / pageSize) || 1);
  if (page < maxPage) {
    page += 1;
    await loadOrders(lastQuery);
  }
});

$("#upload-prev-page").addEventListener("click", async () => {
  if (uploadRecPage > 1) {
    uploadRecPage -= 1;
    await loadUploadRecords();
  }
});
$("#upload-next-page").addEventListener("click", async () => {
  const maxPage = Math.max(1, Math.ceil(uploadRecTotal / uploadRecPageSize) || 1);
  if (uploadRecPage < maxPage) {
    uploadRecPage += 1;
    await loadUploadRecords();
  }
});

$("#btn-recalc").addEventListener("click", async () => {
  if (!currentOrderId) return;
  setMessage("#action-feedback", "msg-info", ["正在重新计算风险，请稍候…"]);
  $("#ai-panel").hidden = true;
  try {
    await api(`/api/orders/${encodeURIComponent(currentOrderId)}/recalculate`, {
      method: "POST",
    });
    await loadStats();
    await loadOrders(lastQuery);
    await showDetail(currentOrderId);
    setMessage("#action-feedback", "msg-success", [
      "已根据当前数据重新计算并保存。",
      "下方详情与列表已同步更新。",
    ]);
  } catch (err) {
    setMessage("#action-feedback", "msg-error", ["重新计算失败。", String(err.message || err)]);
  }
});

$("#btn-ai").addEventListener("click", async () => {
  if (!currentOrderId) return;
  setMessage("#action-feedback", "msg-info", ["正在生成分析内容，请稍候…"]);
  $("#ai-panel").hidden = true;
  try {
    const r = await api(`/api/ai/risk-summary/${encodeURIComponent(currentOrderId)}`, {
      method: "POST",
    });
    setMessage("#action-feedback", "msg-success", ["已生成分析摘要与沟通草稿，请查看下方各区块。"]);
    renderAiPanel(r);
  } catch (err) {
    setMessage("#action-feedback", "msg-error", ["生成失败。", String(err.message || err)]);
  }
});

loadStats().catch((e) => ($("#stats").innerHTML = `<div class="empty">${esc(String(e))}</div>`));
loadOrders()
  .then(() => updatePagerButtons())
  .catch((e) => {
    $("#order-rows").innerHTML = `<tr><td colspan="8" class="empty">${esc(String(e))}</td></tr>`;
  });
loadUploadRecords().catch((e) => {
  $("#upload-record-rows").innerHTML = `<tr><td colspan="8" class="empty">${esc(String(e))}</td></tr>`;
});

(function patchApiRelativeLinks() {
  const root = apiRoot();
  if (!root) return;
  document.querySelectorAll('a[href^="/api/"]').forEach((a) => {
    const href = a.getAttribute("href");
    if (href) a.href = `${root}${href}`;
  });
  document.querySelectorAll('a[href="/docs"], a[href^="/docs?"]').forEach((a) => {
    a.href = `${root}/docs`;
  });
})();
