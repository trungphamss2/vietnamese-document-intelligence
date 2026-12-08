// Tài liệu: indexed documents with statistics, filters and a drawer showing what was indexed for each one.
import {
  $, api, breakableName, button, cleanExcerpt, copyText, el, emit, emptyState, extensionOf, fileBadge, fold,
  icon, integer, loadDocuments, on, show, state, toast,
} from "./core.js";
import { confirmDialog, navigate, registerPage, registerPaletteSource } from "./shell.js";

const TYPES = [["", "Tất cả"], ["pdf", "PDF"], ["docx", "DOCX"], ["xlsx", "XLSX"]];
const CONTENT_TYPES = { heading: "Tiêu đề", paragraph: "Đoạn văn", table: "Bảng", sheet: "Trang tính", page: "Trang" };
let typeFilter = "";
let loading = false;
let loadError = null;
let drawer = null; // {documentId, data, focusChunk}

// ---------- statistics ----------
function statCard(label, value, sub, iconName) {
  const card = el("div", null, "stat");
  const top = el("div", null, "stat-top");
  top.append(el("span", label, "stat-label"));
  if (iconName) top.append(icon(iconName, "stat-icon"));
  card.append(top, el("span", value, "stat-value"));
  if (sub) card.append(sub instanceof Node ? sub : el("span", sub, "stat-sub"));
  return card;
}

function typeBreakdown(docs) {
  const counts = { pdf: 0, docx: 0, xlsx: 0 };
  for (const d of docs) {
    const ext = extensionOf(d.filename);
    if (ext in counts) counts[ext] += 1;
  }
  const total = docs.length || 1;
  const wrap = el("div", null, "breakdown");
  const bar = el("div", null, "breakdown-bar");
  const legend = el("div", null, "breakdown-legend");
  for (const [ext, count] of Object.entries(counts)) {
    const seg = el("span", null, `seg ${ext}`);
    seg.style.width = `${(count / total) * 100}%`;
    bar.append(seg);
    const item = el("span", null, "legend-item");
    item.append(el("span", null, `legend-dot ${ext}`), el("span", `${ext.toUpperCase()} ${count}`));
    legend.append(item);
  }
  wrap.append(bar, legend);
  return wrap;
}

function renderStats() {
  const docs = state.documents;
  const chunks = docs.reduce((sum, d) => sum + d.chunks, 0);
  const avg = docs.length ? Math.round(chunks / docs.length) : 0;
  const pendingLink = el("a", state.pendingJobs ? "Xem tiến độ" : "Không có việc đang chờ", "stat-sub link");
  pendingLink.href = "#/hoat-dong";
  $("doc-stats").replaceChildren(
    statCard("Tài liệu", state.documentsLoaded ? integer(docs.length) : "–", "Nguồn duy nhất để trả lời", "files"),
    statCard("Đoạn văn bản", state.documentsLoaded ? integer(chunks) : "–", docs.length ? `Trung bình ${avg} đoạn mỗi tài liệu` : null, "layers"),
    statCard("Theo định dạng", null, typeBreakdown(docs), "file"),
    statCard("Đang lập chỉ mục", integer(state.pendingJobs), pendingLink, "activity"),
  );
  $("doc-stats").children[2].querySelector(".stat-value").remove();
}

// ---------- table ----------
function renderTypeFilter() {
  const box = $("doc-type-filter");
  box.replaceChildren();
  for (const [value, label] of TYPES) {
    const count = value ? state.documents.filter((d) => extensionOf(d.filename) === value).length : state.documents.length;
    const b = button(null, `segment${typeFilter === value ? " active" : ""}`);
    b.setAttribute("role", "radio");
    b.setAttribute("aria-checked", String(typeFilter === value));
    b.append(el("span", label), el("span", count, "segment-count"));
    b.addEventListener("click", () => {
      typeFilter = value;
      renderTable();
    });
    box.append(b);
  }
}

function visibleDocuments() {
  const query = fold($("doc-filter").value.trim());
  const sort = $("doc-sort").value;
  const docs = state.documents.filter((d) => (!typeFilter || extensionOf(d.filename) === typeFilter) && fold(d.filename).includes(query));
  if (sort === "chunks") docs.sort((a, b) => b.chunks - a.chunks);
  else if (sort === "type") docs.sort((a, b) => extensionOf(a.filename).localeCompare(extensionOf(b.filename)) || a.filename.localeCompare(b.filename));
  else docs.sort((a, b) => a.filename.localeCompare(b.filename, "vi"));
  return docs;
}

function rowActions(doc) {
  const box = el("div", null, "row-actions");
  const askBtn = button(null, "icon-btn", "chat", `Hỏi về ${doc.filename}`);
  askBtn.addEventListener("click", (event) => {
    event.stopPropagation();
    emit("ask", { query: "", documentId: doc.document_id });
  });
  const searchBtn = button(null, "icon-btn", "search", `Tìm trong ${doc.filename}`);
  searchBtn.addEventListener("click", (event) => {
    event.stopPropagation();
    emit("search-in", { documentId: doc.document_id });
  });
  const del = button(null, "icon-btn danger", "trash", `Xóa ${doc.filename}`);
  del.addEventListener("click", (event) => {
    event.stopPropagation();
    deleteDocument(doc);
  });
  box.append(askBtn, searchBtn, del);
  return box;
}

function renderTable() {
  renderTypeFilter();
  const rows = $("doc-rows");
  rows.replaceChildren();
  if (loading && !state.documentsLoaded) {
    for (let i = 0; i < 4; i += 1) {
      const tr = el("tr", null, "row-loading");
      const td = el("td");
      td.colSpan = 4;
      const sk = el("div", null, "skeleton one");
      sk.append(el("span"));
      td.append(sk);
      tr.append(td);
      rows.append(tr);
    }
    return;
  }
  const docs = visibleDocuments();
  for (const doc of docs) {
    const tr = el("tr", null, "clickable");
    const nameCell = el("td");
    const open = el("button", null, "doc-open");
    open.type = "button";
    const text = el("span", null, "doc-text");
    const title = el("span", null, "doc-title");
    title.append(breakableName(doc.filename));
    text.append(title, el("span", doc.document_id.slice(0, 16), "doc-id"));
    open.append(fileBadge(doc.filename), text);
    open.addEventListener("click", () => openDocument(doc.document_id));
    nameCell.append(open);
    const typeCell = el("td", (extensionOf(doc.filename) || "–").toUpperCase(), "col-type muted");
    const chunkCell = el("td", integer(doc.chunks), "num tabular");
    const actionCell = el("td", null, "col-actions");
    actionCell.append(rowActions(doc));
    tr.append(nameCell, typeCell, chunkCell, actionCell);
    tr.addEventListener("click", (event) => {
      if (!event.target.closest("button")) openDocument(doc.document_id);
    });
    rows.append(tr);
  }
  if (!docs.length) {
    const tr = el("tr", null, "empty-row");
    const td = el("td");
    td.colSpan = 4;
    if (state.documents.length) {
      td.append(emptyState("search", "Không có tài liệu nào khớp", "Đổi từ khóa hoặc bộ lọc định dạng."));
    } else if (!loadError) {
      const upload = button("Tải tài liệu lên", "btn btn-primary", "upload");
      upload.addEventListener("click", () => emit("open-upload"));
      td.append(emptyState("files", "Chưa có tài liệu nào", "Tải lên PDF, DOCX hoặc XLSX để bắt đầu hỏi đáp.", upload));
    }
    tr.append(td);
    rows.append(tr);
  }
}

export async function refreshDocuments() {
  loading = true;
  loadError = null;
  show($("docs-error"), false);
  renderTable();
  try {
    await loadDocuments();
  } catch (err) {
    loadError = err;
    if (err.status !== 401) {
      $("docs-error").replaceChildren(icon("alert"), el("span", err.message));
      show($("docs-error"), true);
    }
  } finally {
    loading = false;
    renderStats();
    renderTable();
  }
}

async function deleteDocument(doc) {
  const ok = await confirmDialog("Xóa tài liệu?", `"${doc.filename}" sẽ bị xóa khỏi chỉ mục (vector và BM25) và không còn được dùng để trả lời. Không thể hoàn tác.`);
  if (!ok) return;
  try {
    await api(`/documents/${encodeURIComponent(doc.document_id)}`, { method: "DELETE" });
    toast(`Đã xóa "${doc.filename}".`);
    if ($("doc-drawer").open) $("doc-drawer").close();
    refreshDocuments();
  } catch (err) {
    toast(err.message, "error");
  }
}

// ---------- drawer ----------
function chunkCard(chunk, query) {
  const card = el("article", null, `chunk ${chunk.content_type}`);
  card.id = `chunk-${chunk.chunk_id}`;
  const head = el("div", null, "chunk-head");
  head.append(el("span", `#${chunk.chunk_index + 1}`, "chunk-index"));
  if (chunk.page) head.append(el("span", `Trang ${chunk.page}`, "chunk-tag"));
  head.append(el("span", CONTENT_TYPES[chunk.content_type] || chunk.content_type, "chunk-tag"));
  if (chunk.token_count) head.append(el("span", `${chunk.token_count} token`, "chunk-tag muted"));
  const spacer = el("span", null, "spacer");
  const copy = button(null, "icon-btn sm", "copy", "Sao chép đoạn này");
  copy.addEventListener("click", () => copyText(chunk.text, "Đã sao chép đoạn văn bản."));
  head.append(spacer, copy);
  const body = el("div", null, "chunk-text");
  const text = chunk.content_type === "table" || chunk.content_type === "sheet" ? chunk.text : cleanExcerpt(chunk.text);
  if (query) {
    const words = query.toLowerCase().split(/\s+/).filter((w) => w.length >= 2);
    const fragment = document.createDocumentFragment();
    let rest = text;
    while (rest) {
      const lower = rest.toLowerCase();
      let best = -1;
      let len = 0;
      for (const w of words) {
        const at = lower.indexOf(w);
        if (at !== -1 && (best === -1 || at < best)) {
          best = at;
          len = w.length;
        }
      }
      if (best === -1) {
        fragment.append(rest);
        break;
      }
      fragment.append(rest.slice(0, best), el("mark", rest.slice(best, best + len)));
      rest = rest.slice(best + len);
    }
    body.append(fragment);
  } else {
    body.textContent = text;
  }
  card.append(head, body);
  return card;
}

function renderChunks() {
  const box = $("drawer-chunks");
  box.replaceChildren();
  if (!drawer || !drawer.data) return;
  const query = $("chunk-filter").value.trim();
  const folded = fold(query);
  const chunks = drawer.data.chunks.filter((c) => !folded || fold(c.text).includes(folded));
  let page = null;
  for (const chunk of chunks) {
    if (chunk.page !== page && chunk.page) {
      page = chunk.page;
      box.append(el("div", `Trang ${page}`, "page-divider"));
    }
    box.append(chunkCard(chunk, query));
  }
  if (!chunks.length) box.append(emptyState("search", "Không có đoạn nào khớp", null));
  if (drawer.focusChunk) {
    const target = document.getElementById(`chunk-${drawer.focusChunk}`);
    if (target) {
      target.classList.add("focused");
      requestAnimationFrame(() => target.scrollIntoView({ block: "center" }));
    }
    drawer.focusChunk = null;
  }
}

function metaItem(label, value, copyValue) {
  const item = el("div");
  const dd = el("dd");
  dd.append(el("span", value));
  if (copyValue) {
    const copy = button(null, "icon-btn sm", "copy", `Sao chép ${label.toLowerCase()}`);
    copy.addEventListener("click", () => copyText(copyValue, "Đã sao chép."));
    dd.append(copy);
  }
  item.append(el("dt", label), dd);
  return item;
}

function renderDrawerHead(doc, data) {
  const filename = (data && data.filename) || (doc && doc.filename) || drawer.documentId;
  const badge = $("drawer-badge");
  badge.className = `file-badge ${extensionOf(filename)}`;
  badge.textContent = (extensionOf(filename) || "file").toUpperCase();
  $("drawer-title").replaceChildren(breakableName(filename));
  $("drawer-sub").textContent = data
    ? `${integer(data.total_chunks)} đoạn${data.pages ? ` · ${data.pages} trang` : ""}`
    : "Đang tải nội dung…";

  const actions = $("drawer-actions");
  actions.replaceChildren();
  const askBtn = button("Hỏi về tài liệu này", "btn btn-primary btn-sm", "chat");
  askBtn.addEventListener("click", () => {
    $("doc-drawer").close();
    emit("ask", { query: "", documentId: drawer.documentId });
  });
  const searchBtn = button("Tìm trong tài liệu", "btn btn-outline btn-sm", "search");
  searchBtn.addEventListener("click", () => {
    $("doc-drawer").close();
    emit("search-in", { documentId: drawer.documentId });
  });
  actions.append(askBtn, searchBtn, el("span", null, "spacer"));
  if (doc) {
    const del = button("Xóa", "btn btn-ghost btn-sm danger-text", "trash");
    del.addEventListener("click", () => deleteDocument(doc));
    actions.append(del);
  }

  const meta = $("drawer-meta");
  meta.replaceChildren(metaItem("Mã tài liệu", drawer.documentId, drawer.documentId), metaItem("Định dạng", (extensionOf(filename) || "–").toUpperCase()));
  if (data) {
    const kinds = {};
    for (const c of data.chunks) kinds[c.content_type] = (kinds[c.content_type] || 0) + 1;
    const summary = Object.entries(kinds).map(([k, n]) => `${n} ${(CONTENT_TYPES[k] || k).toLowerCase()}`).join(", ");
    meta.append(metaItem("Thành phần", summary || "–"));
  }
}

export async function openDocument(documentId, chunkId) {
  drawer = { documentId, data: null, focusChunk: chunkId || null };
  const doc = state.documents.find((d) => d.document_id === documentId) || null;
  $("chunk-filter").value = "";
  renderDrawerHead(doc, null);
  const box = $("drawer-chunks");
  const sk = el("div", null, "skeleton");
  sk.append(el("span"), el("span"), el("span"));
  box.replaceChildren(sk);
  if (!$("doc-drawer").open) $("doc-drawer").showModal();
  try {
    const data = await api(`/documents/${encodeURIComponent(documentId)}/chunks`);
    if (!drawer || drawer.documentId !== documentId) return;
    drawer.data = data;
    renderDrawerHead(doc, data);
    renderChunks();
  } catch (err) {
    if (!drawer || drawer.documentId !== documentId) return;
    const message = err.status === 404 ? "Tài liệu này không còn trong chỉ mục, hoặc máy chủ đã tắt API xem nội dung." : err.message;
    const alert = el("div", null, "alert alert-error");
    alert.append(icon("alert"), el("span", message));
    box.replaceChildren(alert);
    $("drawer-sub").textContent = "";
  }
}

// ---------- page ----------
registerPage("docs", {
  section: "Không gian làm việc",
  title: "Tài liệu",
  element: $("view-docs"),
  enter(param) {
    refreshDocuments();
    if (param) openDocument(param);
  },
  actions() {
    const refresh = button("Tải lại", "btn btn-outline btn-sm", "refresh");
    refresh.addEventListener("click", refreshDocuments);
    const upload = button("Tải lên", "btn btn-primary btn-sm", "upload");
    upload.addEventListener("click", () => emit("open-upload"));
    return [refresh, upload];
  },
});

$("doc-filter").addEventListener("input", renderTable);
$("doc-sort").addEventListener("change", renderTable);
$("chunk-filter").addEventListener("input", renderChunks);
$("doc-drawer").addEventListener("close", () => {
  drawer = null;
  if (location.hash.startsWith("#/tai-lieu/")) history.replaceState(null, "", "#/tai-lieu");
});

on("open-document", ({ documentId, chunkId }) => openDocument(documentId, chunkId));
on("documents", () => {
  renderStats();
  renderTable();
});
on("jobs", () => {
  if (!$("view-docs").classList.contains("hidden")) renderStats();
});
on("indexed", () => refreshDocuments());

registerPaletteSource(() =>
  state.documents.map((doc) => ({
    group: "Tài liệu",
    label: doc.filename,
    hint: `${doc.chunks} đoạn`,
    file: doc.filename,
    run: () => {
      navigate("docs");
      openDocument(doc.document_id);
    },
  })),
);
