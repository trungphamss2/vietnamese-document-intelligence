// VietDoc RAG web UI: calls the FastAPI endpoints with the X-API-Key header.
// Everything coming from documents, the server or the LLM is inserted with textContent (never innerHTML).
"use strict";

const KEY_STORAGE = "vietdoc-api-key";
const THEME_STORAGE = "vietdoc-theme";
const $ = (id) => document.getElementById(id);

const state = { asking: false, uploading: false, files: [], documents: [] };

// ---------- DOM helpers ----------
function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (className) node.className = className;
  return node;
}

function icon(name, className) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("class", className ? `icon ${className}` : "icon");
  // Size and stroke also as attributes: the icon stays small and outlined even if style.css fails to load
  const attrs = { width: 18, height: 18, fill: "none", stroke: "currentColor", "stroke-width": 1.8,
    "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" };
  for (const [name, value] of Object.entries(attrs)) svg.setAttribute(name, String(value));
  const use = document.createElementNS(ns, "use");
  use.setAttribute("href", `#i-${name}`);
  svg.append(use);
  return svg;
}

function show(node, visible) {
  node.classList.toggle("hidden", !visible);
}

function button(label, className, iconName) {
  const b = el("button", null, className);
  b.type = "button";
  if (iconName) b.append(icon(iconName));
  if (label) b.append(document.createTextNode(label));
  return b;
}

function extensionOf(filename) {
  const match = /\.([a-z0-9]+)$/i.exec(filename || "");
  return match ? match[1].toLowerCase() : "";
}

// File names have no spaces: offer line breaks after _ . - so a long name wraps between words, not mid-word
function breakableName(name) {
  const fragment = document.createDocumentFragment();
  for (const token of String(name || "").split(/([_.-])/)) {
    if (!token) continue;
    fragment.append(token);
    if (token.length === 1 && "_.-".includes(token)) fragment.append(document.createElement("wbr"));
  }
  return fragment;
}

function fileBadge(filename, small) {
  const ext = extensionOf(filename);
  const badge = el("span", ext ? ext.toUpperCase() : "FILE", `file-badge${small ? " sm" : ""} ${ext}`);
  badge.setAttribute("aria-hidden", "true");
  return badge;
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${decimal(bytes / 1024 / 1024, 1)} MB`;
}

// Vietnamese number formatting: comma as decimal separator
const decimal = (value, digits) => Number(value).toFixed(digits).replace(".", ",");

function formatSeconds(ms) {
  const s = ms / 1000;
  if (s < 60) return `${decimal(s, 1)} giây`;
  return `${Math.floor(s / 60)} phút ${Math.round(s % 60)} giây`;
}

function elapsedSince(start) {
  const s = Math.round((Date.now() - start) / 1000);
  return s < 60 ? `${s} giây` : `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function toast(message, kind = "ok") {
  const node = el("div", null, `toast ${kind}`);
  node.setAttribute("role", "status");
  node.append(icon(kind === "ok" ? "check" : "alert"), el("span", message));
  $("toasts").append(node);
  setTimeout(() => {
    node.classList.add("leaving");
    setTimeout(() => node.remove(), 250);
  }, 4000);
}

// ---------- API ----------
function apiKey() {
  return sessionStorage.getItem(KEY_STORAGE) || "";
}

const ERROR_MESSAGES = {
  401: "API key không đúng hoặc chưa nhập.",
  413: "File vượt quá giới hạn kích thước (20 MB).",
  415: "Định dạng file không được hỗ trợ (chỉ PDF, DOCX, XLSX).",
  429: "Đã hết lượt gọi LLM miễn phí hôm nay. Thử lại vào ngày mai.",
  502: "Lỗi từ nhà cung cấp LLM (có thể đã hết lượt miễn phí trong ngày).",
  504: "LLM phản hồi quá lâu. Thử lại sau.",
  524: "Hết thời gian chờ qua Cloudflare (quá 100 giây). Máy chủ có thể vẫn đang xử lý.",
};

function detailFrom(text) {
  try {
    const body = JSON.parse(text);
    return typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail || body);
  } catch (_) {
    return "";
  }
}

function httpError(status, detail, overrides) {
  const messages = Object.assign({}, ERROR_MESSAGES, overrides || {});
  const base = messages[status] || `Lỗi máy chủ (HTTP ${status}).`;
  const error = new Error(detail && status !== 401 ? `${base} Chi tiết: ${detail}` : base);
  error.status = status;
  if (status === 401) onUnauthorized();
  return error;
}

function networkError() {
  return new Error("Không kết nối được máy chủ (máy chủ đang tắt hoặc mất mạng).");
}

async function api(path, options = {}) {
  const headers = Object.assign({}, options.headers || {}, { "X-API-Key": apiKey() });
  let response;
  try {
    response = await fetch(path, { method: options.method || "GET", headers, body: options.body });
  } catch (_) {
    throw networkError();
  }
  if (response.ok) return response.json();
  if (options.allowNotFound && response.status === 404) return null;
  throw httpError(response.status, detailFrom(await response.text()), options.errorMessages);
}

// Upload with XMLHttpRequest: fetch() cannot report upload progress.
function apiUpload(path, form, { onProgress, errorMessages, allowNotFound } = {}) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", path);
    xhr.setRequestHeader("X-API-Key", apiKey());
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) onProgress(event.loaded / event.total);
    };
    xhr.onerror = () => reject(networkError());
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText));
        } catch (_) {
          reject(new Error("Phản hồi không hợp lệ từ máy chủ."));
        }
      } else if (allowNotFound && xhr.status === 404) {
        resolve(null);
      } else {
        reject(httpError(xhr.status, detailFrom(xhr.responseText), errorMessages));
      }
    };
    xhr.send(form);
  });
}

// ---------- Status, API key, theme ----------
function setStatus(kind, level, text) {
  $(`${kind}-dot`).className = `dot dot-${level}`;
  $(`${kind}-status`).textContent = text;
}

async function checkServer() {
  try {
    const response = await fetch("/health");
    if (response.ok) setStatus("server", "ok", "Máy chủ đang hoạt động");
    else setStatus("server", "error", `Máy chủ lỗi (HTTP ${response.status})`);
  } catch (_) {
    setStatus("server", "error", "Không kết nối được máy chủ");
  }
}

function onUnauthorized() {
  const stored = apiKey();
  setStatus("key", "warn", stored ? "API key không đúng" : "Cần nhập API key");
  if ($("key-dialog").open) return;
  openKeyDialog(stored ? "Máy chủ từ chối API key đang lưu (máy chủ có thể đã đổi key). Nhập lại key." : "");
}

// Message under the key field: kind "error" (key rejected, field marked invalid) or "note"
function setKeyMessage(text, kind = "error") {
  const box = $("key-message");
  box.className = `field-message ${kind}`;
  box.replaceChildren();
  if (text) box.append(icon(kind === "error" ? "alert" : "check"), el("span", text));
  show(box, Boolean(text));
  $("api-key").setAttribute("aria-invalid", text && kind === "error" ? "true" : "false");
}

function openKeyDialog(message) {
  const input = $("api-key");
  input.value = apiKey();
  input.type = "password";
  setKeyMessage(message || "");
  $("key-dialog").showModal();
  input.focus();
  input.select();
}

// Ask the server before keeping a key: a rejected key is reported in the dialog, it is not stored
async function checkKey(key) {
  let response;
  try {
    response = await fetch("/documents", { headers: { "X-API-Key": key } });
  } catch (_) {
    return { error: "Không kết nối được máy chủ. Kiểm tra mạng rồi thử lại." };
  }
  if (response.status === 401) {
    return {
      error: key
        ? "Máy chủ từ chối key này. Kiểm tra lại từng ký tự (phân biệt chữ hoa/thường)."
        : "Máy chủ này yêu cầu API key.",
    };
  }
  if (!response.ok) return { warning: `Đã lưu key nhưng chưa kiểm tra được: máy chủ trả lỗi HTTP ${response.status}.` };
  return {};
}

$("open-key").addEventListener("click", () => openKeyDialog());
$("toggle-key").addEventListener("click", () => {
  const input = $("api-key");
  input.type = input.type === "password" ? "text" : "password";
});
$("clear-key").addEventListener("click", () => {
  sessionStorage.removeItem(KEY_STORAGE);
  $("api-key").value = "";
  setStatus("key", "warn", "Chưa nhập API key");
  setKeyMessage("Đã xóa API key khỏi tab này.", "note");
  $("api-key").focus();
});
$("key-dialog").addEventListener("close", () => setKeyMessage(""));
$("key-form").addEventListener("submit", async (event) => {
  event.preventDefault(); // method="dialog" would close the dialog before the key is checked
  const input = $("api-key");
  const save = $("save-key");
  const value = input.value.trim();
  save.disabled = true; // a disabled default button also blocks Enter while checking
  save.textContent = "Đang kiểm tra…";
  setKeyMessage("");
  const result = await checkKey(value);
  save.disabled = false;
  save.textContent = "Lưu";
  if (result.error) {
    setKeyMessage(result.error);
    input.focus();
    input.select();
    return;
  }
  if (value) sessionStorage.setItem(KEY_STORAGE, value);
  else sessionStorage.removeItem(KEY_STORAGE);
  input.value = "";
  $("key-dialog").close();
  if (result.warning) toast(result.warning, "error");
  else toast(value ? "Đã lưu API key." : "Máy chủ không yêu cầu API key.");
  loadDocuments();
});
document.querySelectorAll("[data-close]").forEach((b) => {
  b.addEventListener("click", () => b.closest("dialog").close());
});

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const dark = theme === "dark";
  $("theme-icon").setAttribute("href", dark ? "#i-sun" : "#i-moon");
  $("theme-label").textContent = dark ? "Giao diện sáng" : "Giao diện tối";
}

$("theme-toggle").addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  localStorage.setItem(THEME_STORAGE, next);
  applyTheme(next);
});

function confirmDialog(title, message) {
  const dialog = $("confirm-dialog");
  $("confirm-title").textContent = title;
  $("confirm-message").textContent = message;
  dialog.returnValue = "";
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "ok"), { once: true });
  });
}

// ---------- Navigation ----------
function switchView(view) {
  document.querySelectorAll(".nav-item").forEach((item) => {
    const active = item.dataset.view === view;
    item.classList.toggle("active", active);
    if (active) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  });
  show($("view-ask"), view === "ask");
  show($("view-docs"), view === "docs");
  document.body.classList.remove("sidebar-open");
  history.replaceState(null, "", location.pathname + location.search + (view === "docs" ? "#tai-lieu" : ""));
  if (view === "docs") loadDocuments();
  else $("question").focus();
}

document.querySelectorAll(".nav-item").forEach((item) => {
  item.addEventListener("click", () => switchView(item.dataset.view));
});
window.addEventListener("hashchange", () => switchView(location.hash === "#tai-lieu" ? "docs" : "ask"));
$("menu-button").addEventListener("click", () => document.body.classList.add("sidebar-open"));
$("sidebar-overlay").addEventListener("click", () => document.body.classList.remove("sidebar-open"));

// ---------- Ask ----------
const SUGGESTIONS = [
  "Tổng giá trị hợp đồng dịch vụ CNTT là bao nhiêu?",
  "Doanh thu thuần quý 3/2026 của công ty là bao nhiêu?",
  "Ai là đại diện Bên A trong biên bản nghiệm thu?",
  "Gói Enterprise trong bảng giá cloud đắt hơn chi phí GPU trong đề xuất dự án bao nhiêu?",
];

function renderSuggestions() {
  const box = $("suggestions");
  for (const text of SUGGESTIONS) {
    const b = button(null, "suggestion");
    b.append(icon("spark"), el("span", text));
    b.addEventListener("click", () => ask(text));
    box.append(b);
  }
}

function scrollToBottom() {
  const thread = $("thread");
  thread.scrollTop = thread.scrollHeight;
}

function botMessage(content) {
  const row = el("article", null, "msg msg-bot");
  const avatar = el("div", null, "avatar");
  avatar.append(icon("spark"));
  row.append(avatar, content);
  return row;
}

function addUserMessage(text) {
  const row = el("div", null, "msg msg-user");
  row.append(el("div", text, "bubble"));
  $("messages").append(row);
}

function addPendingMessage() {
  const card = el("div", null, "bot-card");
  const line = el("div", null, "pending");
  const dots = el("span", null, "typing");
  dots.append(el("span"), el("span"), el("span"));
  const time = el("span", "0 giây", "pending-time");
  line.append(dots, el("span", "Đang tìm trong tài liệu và tổng hợp câu trả lời…"), time);
  const skeleton = el("div", null, "skeleton");
  skeleton.append(el("span"), el("span"), el("span"));
  card.append(line, skeleton);
  const row = botMessage(card);
  $("messages").append(row);
  scrollToBottom();
  const started = Date.now();
  const timer = setInterval(() => {
    time.textContent = elapsedSince(started);
  }, 1000);
  return {
    replace(content) {
      clearInterval(timer);
      row.replaceWith(botMessage(content));
    },
  };
}

const SOFT_HYPHEN = String.fromCharCode(0xad);

function cleanExcerpt(text) {
  // PDF list bullets are extracted as soft hyphens (U+00AD); PDF line wraps are not paragraph breaks
  return String(text || "").split(SOFT_HYPHEN).join("•").replace(/\s+/g, " ").trim();
}

function renderSource(citation, index) {
  const item = el("li", null, "source");
  const top = el("div", null, "source-top");
  const name = el("span", null, "source-name");
  name.append(breakableName(citation.filename));
  top.append(el("span", index, "source-num"), fileBadge(citation.filename, true), name);
  const meta = el("div", null, "source-meta");
  if (citation.page) meta.append(el("span", `Trang ${citation.page}`));
  meta.append(el("span", `Điểm liên quan ${decimal(citation.score, 3)}`));
  const text = cleanExcerpt(citation.excerpt);
  const excerpt = el("blockquote", text, "source-excerpt");
  item.append(top, meta, excerpt);
  if (text.length > 240) {
    excerpt.classList.add("clamp");
    const toggle = button("Xem thêm", "link-btn");
    toggle.addEventListener("click", () => {
      const clamped = excerpt.classList.toggle("clamp");
      toggle.textContent = clamped ? "Xem thêm" : "Thu gọn";
    });
    item.append(toggle);
  }
  return item;
}

function renderDetails(metadata) {
  const m = metadata || {};
  const toggle = button("Chi tiết xử lý", "btn btn-ghost btn-sm details-toggle", "chevron");
  toggle.setAttribute("aria-expanded", "false");
  const grid = el("dl", null, "meta-grid hidden");
  const rows = [
    ["Loại câu hỏi", m.route === "multi_hop" ? "Nhiều bước" : "Đơn giản"],
    ["Thời gian", m.execution_time_ms !== undefined ? formatSeconds(m.execution_time_ms) : "–"],
    ["Lượt tìm kiếm", m.tool_calls ?? "–"],
    ["Đoạn bằng chứng", m.unique_evidence_chunks ?? "–"],
    ["Lượt gọi LLM", m.llm_calls ?? "–"],
    ["Token", m.total_tokens ?? "không rõ"],
    ["Model", m.model || "–", true],
  ];
  if (m.sub_queries && m.sub_queries.length > 1) rows.push(["Truy vấn con", m.sub_queries.join(" · "), true]);
  for (const [label, value, wide] of rows) {
    const cell = el("div", null, wide ? "wide" : "");
    cell.append(el("dt", label), el("dd", value));
    grid.append(cell);
  }
  toggle.addEventListener("click", () => {
    const open = toggle.getAttribute("aria-expanded") !== "true";
    toggle.setAttribute("aria-expanded", String(open));
    show(grid, open);
  });
  return { toggle, panel: grid };
}

function renderAnswer(data) {
  const m = data.metadata || {};
  const insufficient = data.status === "insufficient_evidence";
  const card = el("div", null, "bot-card");

  const head = el("div", null, "bot-head");
  const badge = el("span", null, `badge ${insufficient ? "badge-warn" : "badge-ok"}`);
  badge.append(icon(insufficient ? "info" : "check"), el("span", insufficient ? "Không đủ bằng chứng" : "Đã trả lời"));
  head.append(badge);
  if (m.execution_time_ms !== undefined) {
    const time = el("span", null, "meta");
    time.append(icon("clock"), el("span", formatSeconds(m.execution_time_ms)));
    head.append(time);
  }
  if (m.route === "multi_hop") head.append(el("span", "Nhiều bước", "badge badge-neutral"));
  card.append(head, el("div", data.answer, "answer-text"));

  if (m.unsupported_numbers && m.unsupported_numbers.length) {
    const warn = el("div", null, "alert alert-warn");
    warn.append(icon("alert"), el("span", `Một số con số không tìm thấy trong nguồn, hãy tự kiểm tra: ${m.unsupported_numbers.join(", ")}`));
    card.append(warn);
  }

  const citations = data.citations || [];
  if (citations.length) {
    const sources = el("div", null, "sources");
    sources.append(el("div", `Nguồn (${citations.length})`, "sources-title"));
    const list = el("ol", null, "source-list");
    citations.forEach((c, i) => list.append(renderSource(c, i + 1)));
    sources.append(list);
    card.append(sources);
  }

  const actions = el("div", null, "bot-actions");
  const copy = button("Sao chép", "btn btn-ghost btn-sm", "copy");
  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(data.answer);
      toast("Đã sao chép câu trả lời.");
    } catch (_) {
      toast("Trình duyệt không cho phép sao chép.", "error");
    }
  });
  const details = renderDetails(m);
  actions.append(copy, details.toggle);
  card.append(actions, details.panel);
  return card;
}

function renderAskError(message, query) {
  const card = el("div", null, "bot-card");
  const alert = el("div", null, "alert alert-error");
  const body = el("div", null, "alert-body");
  body.append(el("span", message));
  const retry = button("Thử lại", "btn btn-outline btn-sm", "retry");
  retry.addEventListener("click", () => ask(query));
  body.append(retry);
  alert.append(icon("alert"), body);
  card.append(alert);
  return card;
}

function setAskBusy(busy) {
  state.asking = busy;
  $("question").disabled = busy;
  $("new-chat").disabled = busy;
  updateSendButton();
}

function updateSendButton() {
  $("ask-button").disabled = state.asking || !$("question").value.trim();
}

function autoResize() {
  const box = $("question");
  box.style.height = "auto";
  box.style.height = `${Math.min(box.scrollHeight, 200)}px`;
}

async function ask(query) {
  if (state.asking || !query.trim()) return;
  switchView("ask");
  show($("ask-empty"), false);
  addUserMessage(query);
  $("question").value = "";
  autoResize();
  setAskBusy(true);
  const pending = addPendingMessage();
  try {
    const data = await api("/rag/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query }),
    });
    pending.replace(renderAnswer(data));
  } catch (err) {
    pending.replace(renderAskError(err.message, query));
  } finally {
    setAskBusy(false);
    $("question").focus();
  }
}

$("ask-form").addEventListener("submit", (event) => {
  event.preventDefault();
  ask($("question").value.trim());
});
$("question").addEventListener("input", () => {
  autoResize();
  updateSendButton();
});
$("question").addEventListener("keydown", (event) => {
  // isComposing: Vietnamese input methods (Telex/VNI) compose characters with Enter-free keystrokes
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    $("ask-form").requestSubmit();
  }
});
$("new-chat").addEventListener("click", () => {
  if (state.asking) return;
  $("messages").replaceChildren();
  show($("ask-empty"), true);
  switchView("ask");
});

// ---------- Documents ----------
function renderDocuments() {
  const rows = $("doc-rows");
  const filter = $("doc-filter").value.trim().toLowerCase();
  const docs = state.documents.filter((d) => d.filename.toLowerCase().includes(filter));
  rows.replaceChildren();
  for (const doc of docs) {
    const tr = el("tr");
    const nameCell = el("td");
    const name = el("div", null, "doc-name");
    const text = el("div", null, "doc-text");
    const type = (extensionOf(doc.filename) || "file").toUpperCase();
    const title = el("span", null, "doc-title");
    title.append(breakableName(doc.filename));
    text.append(title, el("span", `${type} · ${doc.chunks} đoạn văn bản`, "doc-meta"));
    name.append(fileBadge(doc.filename), text);
    nameCell.append(name);
    const del = el("button", null, "icon-btn danger");
    del.type = "button";
    del.setAttribute("aria-label", `Xóa ${doc.filename}`);
    del.title = "Xóa khỏi chỉ mục";
    del.append(icon("trash"));
    del.addEventListener("click", () => deleteDocument(doc));
    const actions = el("td", null, "actions");
    actions.append(del);
    tr.append(nameCell, actions);
    rows.append(tr);
  }
  if (!docs.length) {
    const tr = el("tr", null, "empty");
    const message = state.documents.length
      ? "Không có tài liệu nào khớp với từ khóa."
      : "Chưa có tài liệu nào. Hãy tải lên tài liệu đầu tiên ở trên.";
    const td = el("td", message);
    td.colSpan = 2;
    tr.append(td);
    rows.append(tr);
  }
}

function renderDocumentStats(total, chunks) {
  $("stat-docs").textContent = total ?? "–";
  $("stat-chunks").textContent = chunks ?? "–";
  const count = $("nav-doc-count");
  count.textContent = total ?? "";
  show(count, total !== null && total !== undefined);
}

async function loadDocuments() {
  show($("docs-error"), false);
  const refresh = $("refresh-docs");
  refresh.disabled = true;
  try {
    const data = await api("/documents");
    state.documents = data.documents;
    renderDocuments();
    renderDocumentStats(data.total_documents, data.documents.reduce((sum, d) => sum + d.chunks, 0));
    setStatus("key", "ok", "Đã kết nối");
  } catch (err) {
    state.documents = [];
    $("doc-rows").replaceChildren();
    renderDocumentStats(null, null);
    if (err.status !== 401) {
      $("docs-error").replaceChildren(icon("alert"), el("span", err.message));
      show($("docs-error"), true);
    }
  } finally {
    refresh.disabled = false;
  }
}

async function deleteDocument(doc) {
  const ok = await confirmDialog("Xóa tài liệu?", `"${doc.filename}" sẽ bị xóa khỏi chỉ mục và không còn được dùng để trả lời. Không thể hoàn tác.`);
  if (!ok) return;
  try {
    await api(`/documents/${encodeURIComponent(doc.document_id)}`, { method: "DELETE" });
    toast(`Đã xóa "${doc.filename}".`);
    loadDocuments();
  } catch (err) {
    toast(err.message, "error");
  }
}

$("refresh-docs").addEventListener("click", loadDocuments);
$("doc-filter").addEventListener("input", renderDocuments);

// ---------- Upload ----------
const ALLOWED_EXTENSIONS = ["pdf", "docx", "xlsx"];
const STEPS = [
  ["upload", "Tải lên"],
  ["parsing", "Đọc & OCR"],
  ["chunking", "Chia đoạn"],
  ["embedding", "Tạo vector"],
  ["storing", "Lưu chỉ mục"],
];
const STAGE_TEXT = {
  parsing: "Đang đọc tài liệu. File scan cần OCR, có thể mất vài phút mỗi trang.",
  chunking: "Đang chia tài liệu thành các đoạn.",
  embedding: "Đang tạo vector cho từng đoạn.",
  storing: "Đang lưu vào chỉ mục tìm kiếm.",
};
const JOB_ERROR_MESSAGES = {
  400: "File rỗng.",
  415: "Định dạng file không được hỗ trợ (chỉ PDF, DOCX, XLSX).",
  422: "Không đọc được tài liệu (file hỏng hoặc có mật khẩu).",
  500: "Lỗi máy chủ khi lập chỉ mục.",
  503: "Máy chủ đã khởi động lại khi đang xử lý file này. Hãy tải file lên lại.",
};
const UPLOAD_ERRORS = { 429: "Hàng đợi lập chỉ mục đang đầy. Thử lại sau ít phút." };
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const MAX_FILE_BYTES = 20 * 1024 * 1024;

function selectFiles(fileList) {
  show($("upload-result"), false);
  const files = Array.from(fileList || []);
  const rejected = files.filter((f) => !ALLOWED_EXTENSIONS.includes(extensionOf(f.name)) || f.size > MAX_FILE_BYTES);
  if (rejected.length) {
    toast(`Bỏ qua ${rejected.map((f) => `"${f.name}"`).join(", ")}: chỉ nhận PDF, DOCX, XLSX tối đa 20 MB.`, "error");
  }
  state.files = files.filter((f) => !rejected.includes(f));
  const count = state.files.length;
  const total = state.files.reduce((sum, f) => sum + f.size, 0);
  $("dropzone").classList.toggle("has-file", count > 0);
  if (count === 1) $("dropzone-title").replaceChildren(breakableName(state.files[0].name));
  else $("dropzone-title").textContent = count ? `${count} tài liệu đã chọn` : "Kéo thả file vào đây hoặc bấm để chọn";
  $("dropzone-sub").textContent = count
    ? `${formatBytes(total)} · bấm để chọn lại`
    : "Một hoặc nhiều file PDF, DOCX, XLSX · tối đa 20 MB mỗi file";
  $("upload-button").disabled = count === 0;
}

$("upload-file").addEventListener("change", (event) => {
  if (!state.uploading) selectFiles(event.target.files);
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
  if (!state.uploading) selectFiles(event.dataTransfer.files);
});

function setUploading(busy) {
  state.uploading = busy;
  $("upload-file").disabled = busy;
  $("dropzone").classList.toggle("disabled", busy);
  $("upload-button").disabled = busy || state.files.length === 0;
}

function renderSteps(activeKey, failed) {
  const list = $("upload-steps");
  list.replaceChildren();
  const activeIndex = STEPS.findIndex(([key]) => key === activeKey);
  STEPS.forEach(([key, label], index) => {
    let status = "";
    if (activeKey === "done" || index < activeIndex) status = "done";
    else if (index === activeIndex) status = failed ? "failed" : "active";
    const item = el("li", null, `step ${status}`);
    const dot = el("span", null, "step-dot");
    if (status === "done") dot.append(icon("check"));
    else if (status === "failed") dot.append(icon("x"));
    else dot.textContent = String(index + 1);
    item.append(dot, el("span", label, "step-label"));
    list.append(item);
  });
}

function setProgress(mode, fraction) {
  const progress = $("upload-bar").parentElement;
  progress.className = `progress ${mode || ""}`;
  $("upload-bar").style.width = mode ? "" : `${Math.round((fraction || 0) * 100)}%`;
}

function jobErrorMessage(job) {
  const err = job.error || {};
  const base = JOB_ERROR_MESSAGES[err.status_code] || "Lập chỉ mục thất bại.";
  return err.detail ? `${base} Chi tiết: ${err.detail}` : base;
}

// Background indexing: every file of a batch is queued first (the uploads are quick, the server then works
// through them in order even if the page is closed), then each job is polled. No request lasts long enough
// to hit Cloudflare's ~100 s limit. Falls back to the synchronous endpoint when the server disables jobs.
function uploadForm(file) {
  const form = new FormData();
  form.append("file", file);
  form.append("enable_ocr", $("upload-ocr").checked ? "true" : "false");
  return form;
}

async function followJob(job, onUpdate) {
  let failures = 0;
  while (job.status === "queued" || job.status === "running") {
    onUpdate(job);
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

// ----- progress panel: the file being worked on, plus the list of the batch -----
const upload = { current: null, started: 0, timer: null };

function focusItem(item) {
  if (upload.current === item) return;
  upload.current = item;
  upload.started = Date.now();
  const badge = $("upload-badge");
  badge.className = `file-badge ${extensionOf(item.file.name)}`;
  badge.textContent = extensionOf(item.file.name).toUpperCase();
  $("upload-name").textContent = item.file.name;
  $("upload-elapsed").textContent = "0 giây";
}

function setItem(item, text, kind) {
  item.text = text;
  item.kind = kind || "";
  item.row.className = `queue-item ${item.kind}`;
  item.status.textContent = text;
  if (upload.current === item) $("upload-status").textContent = text;
}

function batchRow(item, index) {
  const row = el("li", null, "queue-item");
  const text = el("div", null, "queue-text");
  const name = el("span", null, "queue-name");
  name.append(breakableName(item.file.name));
  const status = el("span", "Chờ tải lên", "queue-status");
  text.append(name, status);
  row.append(el("span", index + 1, "queue-num"), fileBadge(item.file.name, true), text);
  item.row = row;
  item.status = status;
  return row;
}

function showJob(item, job) {
  focusItem(item);
  show($("upload-note"), true);
  setProgress("indeterminate");
  if (job.status === "queued") {
    renderSteps("parsing");
    setItem(item, job.queue_position ? `Đang chờ đến lượt (${job.queue_position} tài liệu phía trước).` : "Đang chờ đến lượt…");
  } else {
    const stage = STAGE_TEXT[job.stage] ? job.stage : "parsing";
    item.step = stage;
    renderSteps(stage);
    setItem(item, STAGE_TEXT[stage], "active");
  }
}

async function queueItem(item) {
  focusItem(item);
  item.step = "upload";
  renderSteps("upload");
  setProgress("", 0);
  const form = uploadForm(item.file);
  const job = await apiUpload("/documents/index/async", form, {
    allowNotFound: true,
    errorMessages: UPLOAD_ERRORS,
    onProgress: (fraction) => {
      setProgress(fraction < 1 ? "" : "indeterminate", fraction);
      setItem(item, fraction < 1
        ? `Đang tải lên… ${Math.round(fraction * 100)}% (${formatBytes(item.file.size)})`
        : "Đã tải lên, máy chủ đang tiếp nhận…", "active");
    },
  });
  if (job !== null) {
    item.job = job;
    item.step = "parsing"; // from here a failure comes from the server-side steps, not from the upload
    setItem(item, "Đã vào hàng đợi.");
    return;
  }
  // Jobs disabled on the server: index synchronously, one file at a time
  item.step = "parsing";
  renderSteps("parsing");
  setProgress("indeterminate");
  setItem(item, "Máy chủ không bật chạy nền: giữ trang mở đến khi xong.", "active");
  item.result = await api("/documents/index", { method: "POST", body: form });
}

function finishItem(item, result, error) {
  if (error) {
    item.error = error.message;
    setItem(item, error.message, "failed");
  } else {
    item.result = result;
    setItem(item, `Xong · ${result.total_chunks} đoạn văn bản`, "done");
  }
  if (upload.current === item) {
    renderSteps(error ? item.step || "upload" : "done", Boolean(error));
    setProgress(error ? "failed" : "done");
  }
}

function showBatchResult(items) {
  const done = items.filter((i) => i.result);
  const failed = items.filter((i) => i.error);
  const result = $("upload-result");
  result.className = `alert ${failed.length ? (done.length ? "alert-warn" : "alert-error") : "alert-ok"}`;
  let message;
  if (items.length === 1) {
    message = failed.length
      ? failed[0].error
      : `Đã lập chỉ mục "${done[0].result.filename}": ${done[0].result.total_chunks} đoạn văn bản. Bạn có thể hỏi về tài liệu này ngay.`;
  } else {
    const chunks = done.reduce((sum, i) => sum + i.result.total_chunks, 0);
    message = `Đã lập chỉ mục ${done.length}/${items.length} tài liệu (${chunks} đoạn văn bản).`;
    if (failed.length) message += ` Lỗi: ${failed.map((i) => `"${i.file.name}"`).join(", ")} (xem danh sách bên trên).`;
  }
  result.replaceChildren(icon(failed.length ? "alert" : "check"), el("span", message));
  show(result, true);
  if (done.length) toast(items.length === 1 ? `Đã lập chỉ mục "${done[0].result.filename}".` : `Đã lập chỉ mục ${done.length} tài liệu.`);
}

$("upload-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!state.files.length || state.uploading) return;
  const items = state.files.map((file) => ({ file }));
  setUploading(true);
  show($("upload-result"), false);
  show($("upload-note"), false);
  const queueList = $("upload-queue");
  queueList.replaceChildren(...items.map(batchRow));
  $("upload-progress").classList.remove("batch-done");
  show(queueList, items.length > 1);
  upload.current = null;
  show($("upload-progress"), true);
  upload.timer = setInterval(() => {
    $("upload-elapsed").textContent = elapsedSince(upload.started);
  }, 1000);

  try {
    // 1. Queue every file (a failed upload does not stop the others)
    for (const item of items) {
      try {
        await queueItem(item);
        if (item.result) finishItem(item, item.result);
      } catch (err) {
        finishItem(item, null, err);
      }
    }
    // 2. Follow the jobs in queue order: the server runs them one by one in that order
    for (const item of items.filter((i) => i.job && !i.error)) {
      try {
        finishItem(item, await followJob(item.job, (job) => showJob(item, job)));
      } catch (err) {
        finishItem(item, null, err);
      }
    }
    if (items.length === 1) {
      $("upload-status").textContent = items[0].result ? `Hoàn tất sau ${elapsedSince(upload.started)}.` : "Không thành công.";
    } else {
      $("upload-progress").classList.add("batch-done"); // the list and the summary tell the whole story
    }
    show($("upload-note"), false);
    if (items.some((i) => i.result)) {
      $("upload-form").reset();
      selectFiles([]); // also hides the result box, so the result is shown after it
      loadDocuments();
    }
    showBatchResult(items);
  } finally {
    clearInterval(upload.timer);
    setUploading(false);
  }
});

// ---------- Start ----------
applyTheme(document.documentElement.dataset.theme === "dark" ? "dark" : "light");
renderSuggestions();
checkServer();
if (location.hash === "#tai-lieu") switchView("docs");
else {
  loadDocuments();
  $("question").focus();
}
