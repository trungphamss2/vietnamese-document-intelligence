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

  let detail = "";
  try {
    const body = await response.json();
    detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail || body);
  } catch (_) {
    detail = "";
  }
  const messages = {
    401: "API key không đúng hoặc chưa nhập.",
    413: "File vượt quá 20 MB.",
    415: "Định dạng file không được hỗ trợ (chỉ PDF, DOCX, XLSX).",
    429: "Đã hết lượt gọi LLM miễn phí hôm nay. Thử lại vào ngày mai.",
    502: "Lỗi từ nhà cung cấp LLM (có thể đã hết lượt miễn phí trong ngày).",
    504: "LLM phản hồi quá lâu. Thử lại sau.",
    524: "Hết thời gian chờ qua Cloudflare (quá 100 giây). Máy chủ có thể vẫn đang xử lý.",
  };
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

$("upload-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = $("upload-file").files[0];
  if (!file) return;
  const button = $("upload-button");
  const result = $("upload-result");
  button.disabled = true;
  result.className = "muted";
  result.textContent = `Đang xử lý "${file.name}"…`;
  show(result, true);
  const form = new FormData();
  form.append("file", file);
  form.append("enable_ocr", $("upload-ocr").checked ? "true" : "false");
  try {
    const data = await api("/documents/index", { method: "POST", body: form });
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
