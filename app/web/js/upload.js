// Upload dialog: several files queued as background indexing jobs, each followed until it finishes.
// Every file is uploaded first (quick), then the server indexes them one by one even if the page is closed.
// No request lasts long enough to hit Cloudflare's ~100 s limit. Falls back to the synchronous endpoint when
// the server disables background jobs.
import {
  $, api, apiUpload, breakableName, button, el, emit, extensionOf, fileBadge, formatBytes, on, show, sleep, toast,
} from "./core.js";
import { registerCommand } from "./shell.js";

const ALLOWED = ["pdf", "docx", "xlsx"];
const MAX_BYTES = 20 * 1024 * 1024;
const STAGES = { parsing: "Đọc & OCR", chunking: "Chia đoạn", embedding: "Tạo vector", storing: "Lưu chỉ mục" };
const JOB_ERRORS = {
  400: "File rỗng.",
  415: "Định dạng file không được hỗ trợ (chỉ PDF, DOCX, XLSX).",
  422: "Không đọc được tài liệu (file hỏng hoặc có mật khẩu).",
  500: "Lỗi máy chủ khi lập chỉ mục.",
  503: "Máy chủ đã khởi động lại khi đang xử lý file này. Hãy tải file lên lại.",
};
const UPLOAD_ERRORS = { 429: "Hàng đợi lập chỉ mục đang đầy. Thử lại sau ít phút." };

let items = []; // {file, row, status, bar, state: "ready"|"uploading"|"queued"|"running"|"done"|"failed", job, result, error}
let running = false;

function setItem(item, stateName, text, progress) {
  item.state = stateName;
  item.row.className = `upload-item ${stateName}`;
  item.status.textContent = text;
  if (progress === undefined) item.bar.parentElement.className = `progress sm ${stateName === "running" || stateName === "queued" ? "indeterminate" : stateName}`;
  else {
    item.bar.parentElement.className = "progress sm";
    item.bar.style.width = `${Math.round(progress * 100)}%`;
  }
  if (stateName !== "uploading") item.bar.style.width = "";
  show(item.remove, stateName === "ready");
}

function itemRow(item) {
  const row = el("li", null, "upload-item ready");
  const text = el("div", null, "upload-item-text");
  const name = el("span", null, "upload-item-name");
  name.append(breakableName(item.file.name));
  const status = el("span", formatBytes(item.file.size), "upload-item-status");
  const progress = el("div", null, "progress sm hidden");
  const bar = el("div", null, "progress-bar");
  progress.append(bar);
  text.append(name, status, progress);
  const remove = button(null, "icon-btn sm", "x", `Bỏ ${item.file.name}`);
  remove.addEventListener("click", () => {
    items = items.filter((i) => i !== item);
    row.remove();
    updateFooter();
  });
  row.append(fileBadge(item.file.name, "sm"), text, remove);
  Object.assign(item, { row, status, bar, remove });
  return row;
}

function addFiles(fileList) {
  const files = Array.from(fileList || []);
  const rejected = files.filter((f) => !ALLOWED.includes(extensionOf(f.name)) || f.size > MAX_BYTES);
  if (rejected.length) {
    toast(`Bỏ qua ${rejected.map((f) => `"${f.name}"`).join(", ")}: chỉ nhận PDF, DOCX, XLSX tối đa 20 MB.`, "error");
  }
  if (items.length && items.every((i) => i.state === "done" || i.state === "failed")) {
    items = []; // a finished batch is cleared when new files are chosen
    $("upload-list").replaceChildren();
  }
  for (const file of files.filter((f) => !rejected.includes(f))) {
    if (items.some((i) => i.file.name === file.name && i.file.size === file.size && i.state === "ready")) continue;
    const item = { file, state: "ready" };
    items.push(item);
    $("upload-list").append(itemRow(item));
  }
  updateFooter();
}

function updateFooter() {
  const ready = items.filter((i) => i.state === "ready").length;
  const button = $("upload-button");
  button.disabled = running || ready === 0;
  button.textContent = running ? "Đang xử lý…" : ready > 1 ? `Tải lên ${ready} tài liệu` : "Tải lên";
  $("dropzone").classList.toggle("compact", items.length > 0);
  show($("upload-note"), running);
}

function jobErrorMessage(job) {
  const err = job.error || {};
  const base = JOB_ERRORS[err.status_code] || "Lập chỉ mục thất bại.";
  return err.detail ? `${base} Chi tiết: ${err.detail}` : base;
}

function form(file) {
  const data = new FormData();
  data.append("file", file);
  data.append("enable_ocr", $("upload-ocr").checked ? "true" : "false");
  return data;
}

async function queue(item) {
  setItem(item, "uploading", "Đang tải lên… 0%", 0);
  show(item.bar.parentElement, true);
  const data = form(item.file);
  const job = await apiUpload("/documents/index/async", data, {
    allowNotFound: true,
    errorMessages: UPLOAD_ERRORS,
    onProgress: (fraction) => {
      if (fraction < 1) setItem(item, "uploading", `Đang tải lên… ${Math.round(fraction * 100)}%`, fraction);
      else setItem(item, "queued", "Đã tải lên, máy chủ đang tiếp nhận…");
    },
  });
  if (job !== null) {
    item.job = job;
    setItem(item, "queued", "Đã vào hàng đợi.");
    emit("job-submitted");
    return;
  }
  // Background jobs disabled on the server: index synchronously, one file at a time
  setItem(item, "running", "Máy chủ không bật chạy nền: giữ trang mở đến khi xong.");
  item.result = await api("/documents/index", { method: "POST", body: data });
}

async function follow(item) {
  let job = item.job;
  let failures = 0;
  while (job.status === "queued" || job.status === "running") {
    if (job.status === "queued") {
      setItem(item, "queued", job.queue_position ? `Đang chờ (${job.queue_position} tài liệu phía trước).` : "Đang chờ đến lượt…");
    } else {
      setItem(item, "running", `${STAGES[job.stage] || "Đang xử lý"}…`);
    }
    await sleep(2000);
    try {
      job = await api(`/jobs/${encodeURIComponent(job.job_id)}`);
      failures = 0;
    } catch (err) {
      failures += 1; // tolerate a few dropped polls (tunnel hiccup); the job keeps running server-side
      if (failures >= 5) throw new Error(`Mất kết nối khi theo dõi tiến độ. ${err.message}`);
    }
  }
  if (job.status === "failed") throw new Error(jobErrorMessage(job));
  return job.result;
}

function finish(item, result, error) {
  if (error) {
    item.error = error.message;
    setItem(item, "failed", error.message);
  } else {
    item.result = result;
    setItem(item, "done", `Xong · ${result.total_chunks} đoạn văn bản`);
    emit("indexed", result);
  }
}

async function start() {
  const batch = items.filter((i) => i.state === "ready");
  if (!batch.length || running) return;
  running = true;
  updateFooter();
  for (const item of batch) {
    try {
      await queue(item);
      if (item.result) finish(item, item.result);
    } catch (err) {
      finish(item, null, err);
    }
  }
  // The server runs the jobs one by one in queue order, so they are followed in that order
  for (const item of batch.filter((i) => i.job && !i.error)) {
    try {
      finish(item, await follow(item));
    } catch (err) {
      finish(item, null, err);
    }
  }
  running = false;
  updateFooter();
  const done = batch.filter((i) => i.result).length;
  const failed = batch.length - done;
  if (failed && done) toast(`Đã lập chỉ mục ${done}/${batch.length} tài liệu; ${failed} file lỗi.`, "error");
  else if (failed) toast(batch.length === 1 ? `Không lập chỉ mục được "${batch[0].file.name}".` : `${failed} file lỗi, không có tài liệu nào được thêm.`, "error");
  else toast(done === 1 ? `Đã lập chỉ mục "${batch[0].file.name}".` : `Đã lập chỉ mục ${done} tài liệu.`);
}

export function openUpload() {
  if (!$("upload-dialog").open) $("upload-dialog").showModal();
  updateFooter();
}

$("upload-file").addEventListener("change", (event) => {
  addFiles(event.target.files);
  event.target.value = ""; // choosing the same file again still fires "change"
});
const dropzone = $("dropzone");
["dragenter", "dragover"].forEach((type) => {
  dropzone.addEventListener(type, (event) => {
    event.preventDefault();
    dropzone.classList.add("dragging");
  });
});
["dragleave", "drop"].forEach((type) => {
  dropzone.addEventListener(type, () => dropzone.classList.remove("dragging"));
});
dropzone.addEventListener("drop", (event) => {
  event.preventDefault();
  addFiles(event.dataTransfer.files);
});
$("upload-form").addEventListener("submit", (event) => {
  event.preventDefault();
  start();
});

// Dropping files anywhere on the page opens the dialog with them
let dragDepth = 0;
document.addEventListener("dragenter", (event) => {
  if (!event.dataTransfer || !Array.from(event.dataTransfer.types || []).includes("Files")) return;
  dragDepth += 1;
  document.body.classList.add("file-drag");
});
document.addEventListener("dragleave", () => {
  dragDepth = Math.max(0, dragDepth - 1);
  if (!dragDepth) document.body.classList.remove("file-drag");
});
document.addEventListener("dragover", (event) => {
  if (event.dataTransfer && Array.from(event.dataTransfer.types || []).includes("Files")) event.preventDefault();
});
document.addEventListener("drop", (event) => {
  dragDepth = 0;
  document.body.classList.remove("file-drag");
  if (event.defaultPrevented || !event.dataTransfer || !event.dataTransfer.files.length) return;
  event.preventDefault();
  openUpload();
  addFiles(event.dataTransfer.files);
});

on("open-upload", openUpload);
registerCommand({ group: "Thao tác", label: "Tải tài liệu lên", icon: "upload", keywords: "upload tai len index", run: openUpload });

