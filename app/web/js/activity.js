// Hoạt động: recent background indexing jobs (GET /jobs). Polled while jobs are pending, on any page,
// so the sidebar counter stays right; every 30 s otherwise while this page is open.
import { $, api, breakableName, button, clockTime, el, emit, emptyState, fileBadge, formatDuration, icon, integer, on, relativeTime, show } from "./core.js";
import { registerPage } from "./shell.js";

const STATUS = {
  queued: ["Đang chờ", "badge-neutral", "clock"],
  running: ["Đang chạy", "badge-info", "activity"],
  succeeded: ["Hoàn tất", "badge-ok", "check"],
  failed: ["Lỗi", "badge-error", "alert"],
};
const STAGES = { parsing: "Đọc & OCR", chunking: "Chia đoạn", embedding: "Tạo vector", storing: "Lưu chỉ mục", done: "Xong" };
let jobs = [];
let available = true; // false when the server has background indexing turned off
let timer = null;
let visible = false;
let lastError = null;
let updatedAt = null;

function statCard(label, value, kind) {
  const card = el("div", null, `stat${kind ? ` stat-${kind}` : ""}`);
  card.append(el("span", label, "stat-label"), el("span", integer(value), "stat-value"));
  return card;
}

function renderStats() {
  const count = (s) => jobs.filter((j) => j.status === s).length;
  $("job-stats").replaceChildren(
    statCard("Đang chờ", count("queued")),
    statCard("Đang chạy", count("running"), count("running") ? "info" : null),
    statCard("Hoàn tất", count("succeeded"), "ok"),
    statCard("Lỗi", count("failed"), count("failed") ? "error" : null),
  );
}

function durationOf(job) {
  if (!job.started_at) return null;
  const end = job.finished_at ? new Date(job.finished_at) : new Date();
  return end - new Date(job.started_at);
}

function renderRows() {
  const rows = $("job-rows");
  rows.replaceChildren();
  for (const job of jobs) {
    const tr = el("tr");
    const file = el("td");
    const name = el("div", null, "doc-name");
    const text = el("div", null, "doc-text");
    const title = el("span", null, "doc-title");
    title.append(breakableName(job.filename));
    text.append(title);
    if (job.status === "failed" && job.error) text.append(el("span", job.error.detail, "row-error"));
    name.append(fileBadge(job.filename, "sm"), text);
    file.append(name);

    const [label, kind, iconName] = STATUS[job.status] || [job.status, "badge-neutral", "info"];
    const statusCell = el("td");
    const badge = el("span", null, `badge ${kind}`);
    badge.append(icon(iconName), el("span", label));
    statusCell.append(badge);
    if (job.status === "running" && job.stage) statusCell.append(el("span", STAGES[job.stage] || job.stage, "cell-sub"));
    if (job.status === "queued" && job.queue_position) statusCell.append(el("span", `${job.queue_position} việc phía trước`, "cell-sub"));

    const started = el("td", relativeTime(job.created_at), "muted col-hide-sm");
    started.title = new Date(job.created_at).toLocaleString("vi-VN");
    const duration = el("td", formatDuration(durationOf(job)), "num tabular col-hide-sm");
    const result = el("td", null, "num");
    if (job.result) {
      const link = el("a", `${integer(job.result.total_chunks)} đoạn`);
      link.href = `#/tai-lieu/${encodeURIComponent(job.result.document_id)}`;
      result.append(link);
    } else {
      result.textContent = job.error ? `HTTP ${job.error.status_code}` : "–";
      result.classList.add("muted");
    }
    tr.append(file, statusCell, started, duration, result);
    rows.append(tr);
  }
  if (!jobs.length) {
    const tr = el("tr", null, "empty-row");
    const td = el("td");
    td.colSpan = 5;
    const message = available
      ? ["Chưa có việc lập chỉ mục nào", "Tài liệu tải lên từ giao diện này hoặc qua POST /documents/index/async sẽ hiện ở đây."]
      : ["Máy chủ đang tắt lập chỉ mục chạy nền", "ASYNC_INDEXING_ENABLED=false: tài liệu được lập chỉ mục ngay trong request tải lên."];
    const upload = available ? button("Tải tài liệu lên", "btn btn-outline btn-sm", "upload") : null;
    if (upload) upload.addEventListener("click", () => emit("open-upload"));
    td.append(emptyState("activity", message[0], message[1], upload));
    tr.append(td);
    rows.append(tr);
  }
  $("jobs-updated").textContent = updatedAt ? `Cập nhật lúc ${clockTime(updatedAt)}${jobs.some((j) => j.status === "queued" || j.status === "running") ? " · tự cập nhật mỗi 3 giây" : ""}` : "";
}

export async function refreshJobs() {
  try {
    const data = await api("/jobs?limit=100", { allowNotFound: true });
    available = data !== null;
    const before = new Map(jobs.map((j) => [j.job_id, j.status]));
    jobs = data ? data.jobs : [];
    lastError = null;
    updatedAt = new Date();
    for (const job of jobs) {
      const was = before.get(job.job_id);
      if (was && was !== job.status && job.status === "succeeded") emit("indexed", job.result);
    }
    emit("jobs", { jobs, pending: data ? data.pending : 0 });
  } catch (err) {
    lastError = err;
  }
  if (visible) {
    renderStats();
    renderRows();
    show($("jobs-error"), Boolean(lastError) && lastError.status !== 401);
    if (lastError) $("jobs-error").replaceChildren(icon("alert"), el("span", lastError.message));
  }
  schedule();
}

function schedule() {
  clearTimeout(timer);
  const pending = jobs.some((j) => j.status === "queued" || j.status === "running");
  if (pending) timer = setTimeout(refreshJobs, 3000);
  else if (visible) timer = setTimeout(refreshJobs, 30000);
}

registerPage("activity", {
  section: "Hệ thống",
  title: "Hoạt động",
  element: $("view-activity"),
  enter() {
    visible = true;
    renderStats();
    renderRows();
    refreshJobs();
  },
  leave() {
    visible = false;
    schedule();
  },
  actions() {
    const refresh = button("Làm mới", "btn btn-outline btn-sm", "refresh");
    refresh.addEventListener("click", refreshJobs);
    const upload = button("Tải lên", "btn btn-primary btn-sm", "upload");
    upload.addEventListener("click", () => emit("open-upload"));
    return [refresh, upload];
  },
});

on("job-submitted", refreshJobs);
on("key-changed", refreshJobs);
