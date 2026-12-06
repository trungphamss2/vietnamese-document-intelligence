// VietDoc RAG web UI: calls the FastAPI endpoints with the X-API-Key header.
// Everything coming from documents or the LLM is inserted with textContent (never innerHTML).
"use strict";

const KEY_STORAGE = "vietdoc-api-key";
const $ = (id) => document.getElementById(id);

function apiKey() {
  return sessionStorage.getItem(KEY_STORAGE) || "";
}

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (className) node.className = className;
  return node;
}

function show(node, visible) {
  node.classList.toggle("hidden", !visible);
}

async function api(path, options = {}) {
  const headers = Object.assign({}, options.headers || {}, { "X-API-Key": apiKey() });
  let response;
  try {
    response = await fetch(path, Object.assign({}, options, { headers }));
  } catch (err) {
    throw new Error("Không kết nối được máy chủ (máy chủ đang tắt hoặc mất mạng).");
  }
  if (response.ok) return response.json();
  if (options.allowNotFound && response.status === 404) return null;

  let detail = "";
  try {
    const body = await response.json();
    detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail || body);
  } catch (_) {
    detail = "";
  }
  const messages = Object.assign({
    401: "API key không đúng hoặc chưa nhập.",
    413: "File vượt quá 20 MB.",
    415: "Định dạng file không được hỗ trợ (chỉ PDF, DOCX, XLSX).",
    429: "Đã hết lượt gọi LLM miễn phí hôm nay. Thử lại vào ngày mai.",
    502: "Lỗi từ nhà cung cấp LLM (có thể đã hết lượt miễn phí trong ngày).",
    504: "LLM phản hồi quá lâu. Thử lại sau.",
    524: "Hết thời gian chờ qua Cloudflare (quá 100 giây). Máy chủ có thể vẫn đang xử lý.",
  }, options.errorMessages || {});
  const base = messages[response.status] || `Lỗi máy chủ (HTTP ${response.status}).`;
  throw new Error(detail && response.status !== 401 ? `${base} Chi tiết: ${detail}` : base);
}

// ---------- API key ----------
function renderKeyStatus() {
  $("key-status").textContent = apiKey() ? "Đã lưu cho phiên này" : "Chưa nhập";
}

$("key-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const value = $("api-key").value.trim();
  if (value) sessionStorage.setItem(KEY_STORAGE, value);
  else sessionStorage.removeItem(KEY_STORAGE);
  $("api-key").value = "";
  renderKeyStatus();
  loadDocuments();
});

// ---------- Tabs ----------
document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((t) => {
      t.classList.toggle("active", t === tab);
      t.setAttribute("aria-selected", t === tab ? "true" : "false");
    });
    show($("tab-ask"), tab.dataset.tab === "ask");
    show($("tab-docs"), tab.dataset.tab === "docs");
    if (tab.dataset.tab === "docs") loadDocuments();
  });
});

// ---------- Ask ----------
function renderAnswer(data) {
  const insufficient = data.status === "insufficient_evidence";
  const badge = $("answer-status");
  badge.textContent = insufficient ? "Không đủ bằng chứng" : "Đã trả lời";
  badge.className = "badge " + (insufficient ? "warn" : "ok");
  $("answer-text").textContent = data.answer;

  const list = $("citations");
  list.replaceChildren();
  for (const c of data.citations || []) {
    const item = el("li");
    const head = el("div", null, "cite-head");
    head.append(el("strong", c.filename));
    if (c.page) head.append(el("span", ` · trang ${c.page}`, "muted"));
    head.append(el("span", ` · điểm ${Number(c.score).toFixed(3)}`, "muted"));
    item.append(head, el("blockquote", c.excerpt));
    list.append(item);
  }
  if (!list.children.length) list.append(el("li", "Không có trích dẫn.", "muted"));

  const m = data.metadata || {};
  const rows = [
    ["Loại câu hỏi", m.route === "multi_hop" ? "Nhiều bước (multi-hop)" : "Đơn giản"],
    ["Truy vấn con", (m.sub_queries || []).join(" | ") || "—"],
    ["Lượt tìm kiếm", m.tool_calls],
    ["Đoạn bằng chứng", m.unique_evidence_chunks],
    ["Lượt gọi LLM", m.llm_calls],
    ["Token", m.total_tokens ?? "không rõ"],
    ["Thời gian", `${(m.execution_time_ms / 1000).toFixed(1)} giây`],
    ["Model", m.model],
  ];
  if (m.unsupported_numbers && m.unsupported_numbers.length) {
    rows.push(["Số liệu chưa kiểm chứng", m.unsupported_numbers.join(", ")]);
  }
  const meta = $("answer-meta");
  meta.replaceChildren();
  for (const [label, value] of rows) meta.append(el("dt", label), el("dd", value));
  show($("answer"), true);
}

$("ask-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const query = $("question").value.trim();
  if (!query) return;
  const button = $("ask-button");
  button.disabled = true;
  show($("ask-error"), false);
  show($("answer"), false);
  const started = Date.now();
  const timer = setInterval(() => {
    $("ask-progress").textContent = `Đang tìm và trả lời… ${Math.round((Date.now() - started) / 1000)} giây`;
  }, 500);
  try {
    const data = await api("/rag/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query }),
    });
    renderAnswer(data);
  } catch (err) {
    $("ask-error").textContent = err.message;
    show($("ask-error"), true);
  } finally {
    clearInterval(timer);
    $("ask-progress").textContent = "";
    button.disabled = false;
  }
});

// ---------- Documents ----------
async function loadDocuments() {
  show($("docs-error"), false);
  const rows = $("doc-rows");
  try {
    const data = await api("/documents");
    $("doc-count").textContent = `(${data.total_documents})`;
    rows.replaceChildren();
    for (const d of data.documents) {
      const tr = el("tr");
      const del = el("button", "Xóa", "danger small");
      del.type = "button";
      del.addEventListener("click", () => deleteDocument(d));
      const action = el("td");
      action.append(del);
      tr.append(el("td", d.filename), el("td", d.chunks), action);
      rows.append(tr);
    }
    if (!data.documents.length) {
      const tr = el("tr");
      const td = el("td", "Chưa có tài liệu nào.", "muted");
      td.colSpan = 3;
      tr.append(td);
      rows.append(tr);
    }
  } catch (err) {
    rows.replaceChildren();
    $("doc-count").textContent = "";
    $("docs-error").textContent = err.message;
    show($("docs-error"), true);
  }
}

async function deleteDocument(doc) {
  if (!confirm(`Xóa "${doc.filename}" khỏi chỉ mục? Không thể hoàn tác.`)) return;
  try {
    await api(`/documents/${encodeURIComponent(doc.document_id)}`, { method: "DELETE" });
    loadDocuments();
  } catch (err) {
    $("docs-error").textContent = err.message;
    show($("docs-error"), true);
  }
}

$("refresh-docs").addEventListener("click", loadDocuments);

const STAGE_LABELS = {
  parsing: "đang đọc tài liệu (file scan cần OCR, có thể vài phút mỗi trang)",
  chunking: "đang chia đoạn",
  embedding: "đang tạo vector",
  storing: "đang lưu vào chỉ mục",
};
const JOB_ERROR_MESSAGES = {
  400: "File rỗng.",
  415: "Định dạng file không được hỗ trợ (chỉ PDF, DOCX, XLSX).",
  422: "Không đọc được tài liệu (file hỏng hoặc có mật khẩu).",
  500: "Lỗi máy chủ khi lập chỉ mục.",
};
const UPLOAD_ERRORS = { 429: "Hàng đợi lập chỉ mục đang đầy. Thử lại sau ít phút." };
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function describeJob(job) {
  if (job.status === "queued") {
    return job.queue_position
      ? `Đang chờ trong hàng đợi (${job.queue_position} tài liệu phía trước)…`
      : "Đang chờ đến lượt…";
  }
  return `Đang xử lý "${job.filename}": ${STAGE_LABELS[job.stage] || "đang bắt đầu"}…`;
}

// Background indexing: queue the file, then poll the job (no request lasts long enough to hit
// Cloudflare's ~100 s limit). Falls back to the synchronous endpoint when the server disables jobs.
async function indexInBackground(form, onProgress) {
  let job = await api("/documents/index/async", {
    method: "POST",
    body: form,
    allowNotFound: true,
    errorMessages: UPLOAD_ERRORS,
  });
  if (job === null) {
    onProgress("Đang xử lý (máy chủ không bật chạy nền, cần giữ trang mở)…");
    return api("/documents/index", { method: "POST", body: form });
  }
  let failures = 0;
  while (job.status === "queued" || job.status === "running") {
    onProgress(describeJob(job));
    await sleep(2000);
    try {
      job = await api(`/jobs/${encodeURIComponent(job.job_id)}`);
      failures = 0;
    } catch (err) {
      failures += 1; // tolerate a few dropped polls (tunnel hiccup); the job keeps running server-side
      if (failures >= 5) throw new Error(`Mất kết nối khi theo dõi tiến độ. ${err.message}`);
    }
  }
  if (job.status === "failed") {
    const err = job.error || {};
    const base = JOB_ERROR_MESSAGES[err.status_code] || "Lập chỉ mục thất bại.";
    throw new Error(err.detail ? `${base} Chi tiết: ${err.detail}` : base);
  }
  return job.result;
}

$("upload-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = $("upload-file").files[0];
  if (!file) return;
  const button = $("upload-button");
  const result = $("upload-result");
  button.disabled = true;
  result.className = "muted";
  result.textContent = `Đang tải lên "${file.name}"…`;
  show(result, true);
  const form = new FormData();
  form.append("file", file);
  form.append("enable_ocr", $("upload-ocr").checked ? "true" : "false");
  try {
    const data = await indexInBackground(form, (text) => {
      result.textContent = text;
    });
    result.className = "success";
    result.textContent =
      `Đã lập chỉ mục "${data.filename}": ${data.total_chunks} đoạn, ` +
      `${(data.processing_time_ms / 1000).toFixed(1)} giây.`;
    $("upload-form").reset();
    loadDocuments();
  } catch (err) {
    result.className = "error";
    result.textContent = err.message;
  } finally {
    button.disabled = false;
  }
});

renderKeyStatus();
