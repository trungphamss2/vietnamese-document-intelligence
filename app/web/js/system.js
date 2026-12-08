// Tổng quan hệ thống: server health, index size, API traffic from GET /metrics (Prometheus text), pipeline.
import { $, api, clockTime, decimal, el, formatDuration, icon, integer, on, show, state } from "./core.js";
import { refreshHeader, registerPage } from "./shell.js";

let health = null;
let authRequired = null;
let metrics = null; // parsed samples, or null when /metrics is off
let metricsError = null;
let updatedAt = null;

// Prometheus text format -> [{name, labels, value}]
export function parsePrometheus(text) {
  const samples = [];
  for (const line of String(text).split("\n")) {
    if (!line || line.startsWith("#")) continue;
    const match = /^([a-zA-Z_:][a-zA-Z0-9_:]*)(\{(.*)\})?\s+(\S+)/.exec(line);
    if (!match) continue;
    const labels = {};
    for (const [, key, value] of (match[3] || "").matchAll(/(\w+)="((?:[^"\\]|\\.)*)"/g)) labels[key] = value;
    samples.push({ name: match[1], labels, value: Number(match[4]) });
  }
  return samples;
}

function sum(samples, name, filter = () => true) {
  return samples.filter((s) => s.name === name && filter(s.labels)).reduce((total, s) => total + s.value, 0);
}

// p95 from cumulative histogram buckets: the upper bound of the first bucket holding 95% of the requests
function p95(samples, route, method) {
  const buckets = samples
    .filter((s) => s.name === "vietdoc_http_request_duration_seconds_bucket" && s.labels.route === route && s.labels.method === method)
    .map((s) => ({ le: s.labels.le === "+Inf" ? Infinity : Number(s.labels.le), count: s.value }))
    .sort((a, b) => a.le - b.le);
  const total = buckets.length ? buckets[buckets.length - 1].count : 0;
  if (!total) return null;
  const hit = buckets.find((b) => b.count >= total * 0.95);
  return hit ? hit.le : null;
}

function routeStats(samples) {
  const routes = new Map();
  for (const s of samples.filter((x) => x.name === "vietdoc_http_requests_total")) {
    const key = `${s.labels.method} ${s.labels.route}`;
    const entry = routes.get(key) || { method: s.labels.method, route: s.labels.route, count: 0, errors: 0, clientErrors: 0 };
    entry.count += s.value;
    const status = Number(s.labels.status);
    if (status >= 500) entry.errors += s.value;
    else if (status >= 400) entry.clientErrors += s.value;
    routes.set(key, entry);
  }
  for (const entry of routes.values()) {
    const filter = (l) => l.route === entry.route && l.method === entry.method;
    const total = sum(samples, "vietdoc_http_request_duration_seconds_sum", filter);
    const count = sum(samples, "vietdoc_http_request_duration_seconds_count", filter);
    entry.avg = count ? (total / count) * 1000 : null;
    entry.p95 = p95(samples, entry.route, entry.method);
  }
  return [...routes.values()].filter((r) => !["/metrics", "/health", "/ui", "unmatched"].includes(r.route)).sort((a, b) => b.count - a.count);
}

function stat(label, value, sub, kind, iconName) {
  const card = el("div", null, `stat${kind ? ` stat-${kind}` : ""}`);
  const top = el("div", null, "stat-top");
  top.append(el("span", label, "stat-label"));
  if (iconName) top.append(icon(iconName, "stat-icon"));
  card.append(top, el("span", value, "stat-value"));
  if (sub) card.append(el("span", sub, "stat-sub"));
  return card;
}

function render() {
  const docs = state.documents;
  const chunks = docs.reduce((total, d) => total + d.chunks, 0);
  const jobsOk = metrics ? sum(metrics, "vietdoc_index_jobs_finished_total", (l) => l.status === "succeeded") : null;
  const jobsFailed = metrics ? sum(metrics, "vietdoc_index_jobs_finished_total", (l) => l.status === "failed") : null;
  $("system-stats").replaceChildren(
    stat("Máy chủ", health ? "Hoạt động" : "Không phản hồi", health ? `v${health.version} · ${health.environment}` : "Kiểm tra máy chủ và mạng", health ? "ok" : "error", "server"),
    stat("Xác thực", authRequired === null ? "–" : authRequired ? "Bật" : "Tắt", authRequired ? "Mọi API cần X-API-Key" : authRequired === false ? "Ai có địa chỉ đều gọi được API" : null, authRequired === false ? "warn" : null, "shield"),
    stat("Chỉ mục", `${integer(docs.length)} tài liệu`, `${integer(chunks)} đoạn văn bản`, null, "layers"),
    stat("Lập chỉ mục", metrics ? `${integer(jobsOk)} xong` : `${integer(state.pendingJobs)} đang chờ`, metrics ? `${integer(jobsFailed)} lỗi · ${integer(state.pendingJobs)} đang chờ` : null, null, "activity"),
  );

  const summary = $("traffic-summary");
  const rows = $("route-rows");
  rows.replaceChildren();
  summary.replaceChildren();
  if (!metrics) {
    show($("system-error"), true);
    $("system-error").replaceChildren(icon("info"), el("span", metricsError || "Máy chủ đang tắt số liệu (METRICS_ENABLED=false)."));
    return;
  }
  show($("system-error"), false);
  const routes = routeStats(metrics);
  const total = routes.reduce((t, r) => t + r.count, 0);
  const errors = routes.reduce((t, r) => t + r.errors, 0);
  const rag = routes.find((r) => r.route === "/rag/query");
  const kv = (label, value) => {
    const item = el("div", null, "kv");
    item.append(el("span", label, "kv-label"), el("span", value, "kv-value"));
    return item;
  };
  summary.append(
    kv("Lượt gọi API", integer(total)),
    kv("Lỗi máy chủ (5xx)", total ? `${decimal((errors / total) * 100, 1)}%` : "–"),
    kv("Câu hỏi RAG", rag ? integer(rag.count) : "0"),
    kv("Thời gian trả lời TB", rag && rag.avg !== null ? formatDuration(rag.avg) : "–"),
  );
  for (const r of routes) {
    const tr = el("tr");
    const endpoint = el("td");
    endpoint.append(el("span", r.method, `method method-${r.method.toLowerCase()}`), el("code", r.route, "route"));
    const errorsCell = el("td", r.errors || r.clientErrors ? `${integer(r.errors)} / ${integer(r.clientErrors)}` : "0", `num tabular${r.errors ? " danger-text" : " muted"}`);
    errorsCell.title = "Lỗi máy chủ (5xx) / lỗi phía client (4xx)";
    tr.append(
      endpoint,
      el("td", integer(r.count), "num tabular"),
      errorsCell,
      el("td", r.avg === null ? "–" : formatDuration(r.avg), "num tabular"),
      el("td", r.p95 === null ? "–" : r.p95 === Infinity ? "> 100 giây" : `≤ ${formatDuration(r.p95 * 1000)}`, "num tabular muted col-hide-sm"),
    );
    rows.append(tr);
  }
  if (!routes.length) {
    const tr = el("tr", null, "empty-row");
    const td = el("td", "Chưa có lượt gọi API nào từ khi máy chủ khởi động.", "muted");
    td.colSpan = 5;
    tr.append(td);
    rows.append(tr);
  }
}

function renderPipeline() {
  const steps = [
    ["file", "Đọc tài liệu", "PDF, DOCX, XLSX; trang scan qua PaddleOCR (tiếng Việt), dựng lại bảng và thứ tự đọc 2 cột"],
    ["layers", "Chia đoạn", "Theo cấu trúc: giữ nguyên bảng và tiêu đề, gộp đoạn quá ngắn"],
    ["spark", "Tạo vector", "BAAI/bge-m3 (1024 chiều), lưu trong Qdrant; song song chỉ mục BM25"],
    ["search", "Tìm kiếm lai", "Vector + BM25 hợp nhất bằng RRF, xếp hạng lại bằng bge-reranker-v2-m3"],
    ["activity", "Suy luận", "LangGraph: phân loại câu hỏi, tách truy vấn con, gom bằng chứng"],
    ["shield", "Trả lời có kiểm chứng", "LLM chỉ dùng đoạn bằng chứng; trích dẫn được đối chiếu với đoạn đã truy xuất"],
  ];
  $("pipeline").replaceChildren(
    ...steps.map(([iconName, title, text]) => {
      const li = el("li", null, "pipeline-step");
      const badge = el("span", null, "pipeline-icon");
      badge.append(icon(iconName));
      const body = el("div");
      body.append(el("strong", title), el("span", text));
      li.append(badge, body);
      return li;
    }),
  );
}

export async function refreshSystem() {
  const [healthResult, metricsResult, authResult] = await Promise.allSettled([
    fetch("/health").then((r) => (r.ok ? r.json() : null)),
    api("/metrics", { text: true, allowNotFound: true }),
    fetch("/documents").then((r) => r.status === 401),
  ]);
  health = healthResult.status === "fulfilled" ? healthResult.value : null;
  authRequired = authResult.status === "fulfilled" ? authResult.value : null;
  if (metricsResult.status === "fulfilled") {
    metrics = metricsResult.value === null ? null : parsePrometheus(metricsResult.value);
    metricsError = metricsResult.value === null ? null : undefined;
  } else {
    metrics = null;
    metricsError = metricsResult.reason.message;
  }
  updatedAt = new Date();
  render();
  refreshHeader();
}

registerPage("system", {
  section: "Hệ thống",
  title: "Tổng quan hệ thống",
  element: $("view-system"),
  enter() {
    renderPipeline();
    render();
    refreshSystem();
  },
  actions() {
    const time = el("span", updatedAt ? `Cập nhật ${clockTime(updatedAt)}` : "", "muted small");
    const refresh = el("button", null, "btn btn-outline btn-sm");
    refresh.type = "button";
    refresh.append(icon("refresh"), el("span", "Làm mới"));
    refresh.addEventListener("click", refreshSystem);
    const docs = el("a", null, "btn btn-ghost btn-sm");
    docs.href = "/docs";
    docs.target = "_blank";
    docs.rel = "noopener";
    docs.append(icon("external"), el("span", "API docs"));
    return [time, docs, refresh];
  },
});

on("documents", () => {
  if (!$("view-system").classList.contains("hidden")) render();
});
