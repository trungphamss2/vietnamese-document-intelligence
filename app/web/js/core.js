// Shared helpers of the VietDoc web UI: DOM building, formatting, toasts, API calls and app-wide state.
// Everything coming from documents, the server or the LLM is inserted with textContent (never innerHTML).

export const KEY_STORAGE = "vietdoc-api-key";
export const $ = (id) => document.getElementById(id);

// ---------- app-wide state and events ----------
export const state = {
  documents: [], // [{document_id, filename, chunks}] from GET /documents
  documentsLoaded: false,
  pendingJobs: 0,
};

const listeners = new Map();
export function on(event, handler) {
  if (!listeners.has(event)) listeners.set(event, new Set());
  listeners.get(event).add(handler);
}
export function emit(event, payload) {
  for (const handler of listeners.get(event) || []) handler(payload);
}

// ---------- DOM ----------
export function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (className) node.className = className;
  return node;
}

export function icon(name, className) {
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

export function show(node, visible) {
  node.classList.toggle("hidden", !visible);
}

export function button(label, className, iconName, title) {
  const b = el("button", null, className);
  b.type = "button";
  if (iconName) b.append(icon(iconName));
  if (label) b.append(el("span", label));
  if (title) {
    b.title = title;
    if (!label) b.setAttribute("aria-label", title);
  }
  return b;
}

export function extensionOf(filename) {
  const match = /\.([a-z0-9]+)$/i.exec(filename || "");
  return match ? match[1].toLowerCase() : "";
}

// File names have no spaces: offer line breaks after _ . - so a long name wraps between words, not mid-word
export function breakableName(name) {
  const fragment = document.createDocumentFragment();
  for (const token of String(name || "").split(/([_.-])/)) {
    if (!token) continue;
    fragment.append(token);
    if (token.length === 1 && "_.-".includes(token)) fragment.append(document.createElement("wbr"));
  }
  return fragment;
}

export function fileBadge(filename, size) {
  const ext = extensionOf(filename);
  const badge = el("span", ext ? ext.toUpperCase() : "FILE", `file-badge${size ? ` ${size}` : ""} ${ext}`);
  badge.setAttribute("aria-hidden", "true");
  return badge;
}

export const SOFT_HYPHEN = String.fromCharCode(0xad);

// PDF list bullets are extracted as soft hyphens (U+00AD); PDF line wraps are not paragraph breaks
export function cleanExcerpt(text) {
  return String(text || "").split(SOFT_HYPHEN).join("•").replace(/\s+/g, " ").trim();
}

// Combining accents left by NFD (U+0300-U+036F), written as char codes so no invisible character sits in the source
const COMBINING_MARKS = new RegExp(`[${String.fromCharCode(0x300)}-${String.fromCharCode(0x36f)}]`, "g");

// Lower-case and drop Vietnamese diacritics, for forgiving filters ("hop dong" finds "hợp đồng")
export function fold(text) {
  return String(text || "").normalize("NFD").replace(COMBINING_MARKS, "").replace(/đ/g, "d").replace(/Đ/g, "D").toLowerCase();
}

// Text with the query's words wrapped in <mark>, built from DOM nodes
export function highlighted(text, query) {
  const fragment = document.createDocumentFragment();
  const words = [...new Set(String(query || "").toLowerCase().split(/[^\p{L}\p{N}]+/u).filter((w) => w.length >= 2))];
  if (!words.length) {
    fragment.append(text);
    return fragment;
  }
  const escaped = words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).sort((a, b) => b.length - a.length);
  const pattern = new RegExp(`(${escaped.join("|")})`, "giu");
  for (const part of String(text).split(pattern)) {
    if (!part) continue;
    if (words.includes(part.toLowerCase())) fragment.append(el("mark", part));
    else fragment.append(part);
  }
  return fragment;
}

// ---------- formatting (Vietnamese: comma decimals, dot thousands) ----------
export const decimal = (value, digits) => Number(value).toLocaleString("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
export const integer = (value) => Number(value || 0).toLocaleString("vi-VN");

export function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${decimal(bytes / 1024 / 1024, 1)} MB`;
}

export function formatDuration(ms) {
  if (ms === null || ms === undefined || Number.isNaN(ms)) return "–";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  const s = ms / 1000;
  if (s < 60) return `${decimal(s, 1)} giây`;
  return `${Math.floor(s / 60)} phút ${Math.round(s % 60)} giây`;
}

export function elapsedSince(start) {
  const s = Math.round((Date.now() - start) / 1000);
  return s < 60 ? `${s} giây` : `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export function relativeTime(date) {
  const then = date instanceof Date ? date : new Date(date);
  const s = Math.round((Date.now() - then.getTime()) / 1000);
  if (Number.isNaN(s)) return "–";
  if (s < 45) return "vừa xong";
  if (s < 3600) return `${Math.round(s / 60)} phút trước`;
  if (s < 86400) return `${Math.round(s / 3600)} giờ trước`;
  if (s < 7 * 86400) return `${Math.round(s / 86400)} ngày trước`;
  return then.toLocaleDateString("vi-VN");
}

export function clockTime(date) {
  return (date instanceof Date ? date : new Date(date)).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// ---------- toasts ----------
export function toast(message, kind = "ok") {
  const node = el("div", null, `toast ${kind}`);
  node.setAttribute("role", "status");
  node.append(icon(kind === "ok" ? "check" : kind === "info" ? "info" : "alert"), el("span", message));
  $("toasts").append(node);
  setTimeout(() => {
    node.classList.add("leaving");
    setTimeout(() => node.remove(), 250);
  }, 4200);
}

export async function copyText(text, message = "Đã sao chép.") {
  try {
    await navigator.clipboard.writeText(text);
    toast(message);
  } catch (_) {
    toast("Trình duyệt không cho phép sao chép.", "error");
  }
}

// ---------- local storage (JSON, never throws) ----------
export function readJSON(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch (_) {
    return fallback;
  }
}

export function writeJSON(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
    return true;
  } catch (_) {
    return false; // quota exceeded or storage disabled: the app keeps working without history
  }
}

// ---------- API ----------
export function apiKey() {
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
  if (status === 401) emit("unauthorized");
  return error;
}

function networkError() {
  const error = new Error("Không kết nối được máy chủ (máy chủ đang tắt hoặc mất mạng).");
  error.status = 0;
  return error;
}

// JSON API call with the X-API-Key header. options: method, body (object → JSON), allowNotFound, errorMessages, text
export async function api(path, options = {}) {
  const headers = { "X-API-Key": apiKey() };
  let body = options.body;
  if (body && !(body instanceof FormData) && typeof body !== "string") {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(path, { method: options.method || "GET", headers, body });
  } catch (_) {
    throw networkError();
  }
  if (response.ok) {
    emit("connected");
    return options.text ? response.text() : response.json();
  }
  if (options.allowNotFound && response.status === 404) return null;
  throw httpError(response.status, detailFrom(await response.text()), options.errorMessages);
}

// POST a JSON body to a Server-Sent Events endpoint and hand each event to onEvent(name, data) as it arrives.
// Resolves with the data of the "result" event; an "error" event rejects like an HTTP error with that status.
// Resolves null when the endpoint answers 404 (streaming turned off, or an older server), so callers can fall
// back to the plain endpoint. fetch() is used rather than EventSource, which cannot send X-API-Key.
export async function apiStream(path, body, onEvent, { signal } = {}) {
  let response;
  try {
    response = await fetch(path, {
      method: "POST",
      headers: { "X-API-Key": apiKey(), "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify(body),
      signal,
    });
  } catch (err) {
    if (err.name === "AbortError") throw err;
    throw networkError();
  }
  if (response.status === 404) return null;
  if (!response.ok) throw httpError(response.status, detailFrom(await response.text()));
  emit("connected");

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    let chunk;
    try {
      chunk = await reader.read();
    } catch (err) {
      if (err.name === "AbortError") throw err;
      throw streamCutError();
    }
    if (chunk.done) break;
    buffer += chunk.value.replace(/\r\n/g, "\n");
    let end;
    while ((end = buffer.indexOf("\n\n")) !== -1) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      let name = null;
      const data = [];
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) name = line.slice(6).trim();
        else if (line.startsWith("data:")) data.push(line.slice(5).trim());
      }
      if (!name) continue; // ": keep-alive" comments
      const payload = data.length ? JSON.parse(data.join("\n")) : {};
      if (name === "result") return payload;
      if (name === "error") throw httpError(payload.status_code || 500, payload.detail);
      onEvent(name, payload);
    }
  }
  throw streamCutError();
}

function streamCutError() {
  const error = new Error("Kết nối bị ngắt trước khi có câu trả lời. Thử hỏi lại.");
  error.status = 0;
  return error;
}

// Upload with XMLHttpRequest: fetch() cannot report upload progress.
export function apiUpload(path, form, { onProgress, errorMessages, allowNotFound } = {}) {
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

// ---------- documents (shared by every page) ----------
export async function loadDocuments() {
  const data = await api("/documents");
  state.documents = data.documents || [];
  state.documentsLoaded = true;
  emit("documents", state.documents);
  return state.documents;
}

export function documentById(id) {
  return state.documents.find((d) => d.document_id === id) || null;
}

// Fill a <select> with "all documents" + one option per document, keeping the current choice when possible
export function fillScopeSelect(select, selected) {
  const current = selected !== undefined ? selected : select.value;
  select.replaceChildren(new Option("Tất cả tài liệu", ""));
  for (const doc of state.documents) select.append(new Option(doc.filename, doc.document_id));
  select.value = state.documents.some((d) => d.document_id === current) ? current : "";
}

// Empty-state block used by lists and tables
export function emptyState(iconName, title, text, action) {
  const box = el("div", null, "empty");
  const badge = el("span", null, "empty-icon");
  badge.append(icon(iconName));
  box.append(badge, el("strong", title));
  if (text) box.append(el("p", text));
  if (action) box.append(action);
  return box;
}
