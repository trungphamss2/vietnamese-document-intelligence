// Hỏi đáp: conversations kept in this browser, scope and retrieval options, formatted answers with sources.
import {
  $, api, apiStream, breakableName, button, cleanExcerpt, copyText, decimal, documentById, el, elapsedSince, emit,
  fileBadge, fillScopeSelect, formatDuration, icon, on, readJSON, relativeTime, show, state, toast, writeJSON,
} from "./core.js";
import { confirmDialog, navigate, refreshHeader, registerCommand, registerPage, registerPaletteSource } from "./shell.js";

const STORAGE = "vietdoc-conversations-v1";
const MAX_CONVERSATIONS = 40;
const SUGGESTIONS = [
  "Tổng giá trị hợp đồng dịch vụ CNTT là bao nhiêu?",
  "Doanh thu thuần quý 3/2026 của công ty là bao nhiêu?",
  "Ai là đại diện Bên A trong biên bản nghiệm thu?",
  "Gói Enterprise trong bảng giá cloud đắt hơn chi phí GPU trong đề xuất dự án bao nhiêu?",
];

// conversation: {id, title, createdAt, updatedAt, turns: [{query, scope, at, data?, error?}]}
let conversations = readJSON(STORAGE, []);
let active = null; // conversation shown, null = new conversation
let asking = false;
let pending = null; // {conv, turn, row} while a question is being answered

function save() {
  conversations.sort((a, b) => b.updatedAt - a.updatedAt);
  conversations = conversations.slice(0, MAX_CONVERSATIONS);
  if (!writeJSON(STORAGE, conversations)) toast("Không lưu được lịch sử trên trình duyệt (bộ nhớ đầy).", "error");
  renderRecent();
}

function newId() {
  return `c${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
}

function titleFrom(query) {
  const text = query.replace(/\s+/g, " ").trim();
  return text.length > 60 ? `${text.slice(0, 57)}…` : text;
}

// ---------- sidebar: recent conversations ----------
function renderRecent() {
  const list = $("recent-list");
  list.replaceChildren();
  for (const conv of conversations.slice(0, 12)) {
    const item = el("li", null, `recent-item${active && active.id === conv.id ? " active" : ""}`);
    const link = el("a", null, "recent-link");
    link.href = `#/hoi-dap/${conv.id}`;
    link.append(icon("chat"), el("span", conv.title, "recent-title"));
    const del = button(null, "recent-delete", "x", "Xóa cuộc trò chuyện");
    del.addEventListener("click", (event) => {
      event.preventDefault();
      removeConversation(conv);
    });
    item.append(link, del);
    list.append(item);
  }
  show($("recent-empty"), conversations.length === 0);
}

async function removeConversation(conv) {
  const ok = await confirmDialog("Xóa cuộc trò chuyện?", `"${conv.title}" sẽ bị xóa khỏi lịch sử trên trình duyệt này.`);
  if (!ok) return;
  conversations = conversations.filter((c) => c.id !== conv.id);
  save();
  if (active && active.id === conv.id) navigate("chat", null, { replace: true });
}

// ---------- answer rendering ----------
// A small, safe Markdown subset: paragraphs, "- " / "1. " lists, "|" tables, **bold**, `code`
function inline(text) {
  const fragment = document.createDocumentFragment();
  for (const part of String(text).split(/(\*\*[^*]+\*\*|`[^`]+`)/)) {
    if (!part) continue;
    if (part.startsWith("**") && part.endsWith("**")) fragment.append(el("strong", part.slice(2, -2)));
    else if (part.startsWith("`") && part.endsWith("`")) fragment.append(el("code", part.slice(1, -1)));
    else fragment.append(part);
  }
  return fragment;
}

function tableFrom(lines) {
  const rows = lines
    .filter((line) => !/^\s*\|?\s*:?-{2,}/.test(line))
    .map((line) => line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim()));
  const table = el("table", null, "md-table");
  rows.forEach((cells, i) => {
    const tr = el("tr");
    for (const cell of cells) {
      const td = el(i === 0 ? "th" : "td");
      td.append(inline(cell));
      tr.append(td);
    }
    (i === 0 ? table.createTHead() : (table.tBodies[0] || table.createTBody())).append(tr);
  });
  const wrap = el("div", null, "md-table-wrap");
  wrap.append(table);
  return wrap;
}

export function renderMarkdown(text) {
  const root = el("div", null, "answer-text");
  const lines = String(text || "").replace(/\r/g, "").split("\n");
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) {
      i += 1;
      continue;
    }
    if (/^\s*\|/.test(line)) {
      const block = [];
      while (i < lines.length && /^\s*\|/.test(lines[i])) block.push(lines[i++]);
      root.append(tableFrom(block));
      continue;
    }
    const bullet = /^\s*[-*•]\s+/;
    const numbered = /^\s*\d+[.)]\s+/;
    if (bullet.test(line) || numbered.test(line)) {
      const ordered = numbered.test(line);
      const list = el(ordered ? "ol" : "ul");
      const pattern = ordered ? numbered : bullet;
      while (i < lines.length && pattern.test(lines[i])) {
        const li = el("li");
        li.append(inline(lines[i].replace(pattern, "")));
        list.append(li);
        i += 1;
      }
      root.append(list);
      continue;
    }
    const heading = /^\s*#{1,4}\s+(.*)$/.exec(line);
    if (heading) {
      root.append(el("h4", heading[1]));
      i += 1;
      continue;
    }
    const para = [];
    while (i < lines.length && lines[i].trim() && !/^\s*(\||[-*•]\s|\d+[.)]\s|#{1,4}\s)/.test(lines[i])) para.push(lines[i++].trim());
    const p = el("p");
    para.forEach((piece, index) => {
      if (index) p.append(el("br"));
      p.append(inline(piece));
    });
    root.append(p);
  }
  return root;
}

const CONTENT_TYPES = { heading: "Tiêu đề", paragraph: "Đoạn văn", table: "Bảng", sheet: "Trang tính", page: "Trang" };

function renderSource(citation, index) {
  const item = el("li", null, "source");
  item.id = "";
  const head = el("div", null, "source-head");
  head.append(el("span", index, "source-num"), fileBadge(citation.filename, "sm"));
  const name = el("a", null, "source-name");
  name.href = `#/tai-lieu/${encodeURIComponent(citation.document_id)}`;
  name.title = "Mở tài liệu";
  name.append(breakableName(citation.filename));
  name.addEventListener("click", (event) => {
    event.preventDefault();
    emit("open-document", { documentId: citation.document_id, chunkId: citation.chunk_id });
  });
  head.append(name);
  const meta = el("div", null, "source-meta");
  if (citation.page) meta.append(el("span", `Trang ${citation.page}`));
  meta.append(el("span", CONTENT_TYPES[citation.content_type] || citation.content_type));
  const score = el("span", null, "score");
  const bar = el("span", null, "score-bar");
  const fill = el("span");
  fill.style.width = `${Math.max(4, Math.min(100, Math.round(Number(citation.score) * 100)))}%`;
  bar.append(fill);
  score.append(bar, el("span", decimal(citation.score, 3)));
  score.title = "Điểm liên quan";
  meta.append(score);
  const text = cleanExcerpt(citation.excerpt);
  const excerpt = el("blockquote", text, "source-excerpt");
  item.append(head, meta, excerpt);
  if (text.length > 220) {
    excerpt.classList.add("clamp");
    const toggle = button("Xem thêm", "link-btn");
    toggle.addEventListener("click", () => {
      const clamped = excerpt.classList.toggle("clamp");
      toggle.querySelector("span").textContent = clamped ? "Xem thêm" : "Thu gọn";
    });
    item.append(toggle);
  }
  return item;
}

function renderDetails(m) {
  const grid = el("dl", null, "meta-grid");
  const rows = [
    ["Loại câu hỏi", m.route === "multi_hop" ? "Nhiều bước" : "Đơn giản"],
    ["Thời gian", m.execution_time_ms !== undefined ? formatDuration(m.execution_time_ms) : "–"],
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
  return grid;
}

function scopeChip(scope) {
  if (!scope) return null;
  const chip = el("span", null, "scope-chip");
  chip.append(icon("file"), el("span", scope.filename));
  chip.title = "Chỉ tìm trong tài liệu này";
  return chip;
}

function renderAnswer(turn) {
  const data = turn.data;
  const m = data.metadata || {};
  const insufficient = data.status === "insufficient_evidence";
  const card = el("div", null, "bot-card");

  const head = el("div", null, "bot-head");
  const badge = el("span", null, `badge ${insufficient ? "badge-warn" : "badge-ok"}`);
  badge.append(icon(insufficient ? "info" : "check"), el("span", insufficient ? "Không đủ bằng chứng" : "Đã trả lời"));
  head.append(badge);
  if (m.route === "multi_hop") head.append(el("span", "Nhiều bước", "badge badge-neutral"));
  if (m.execution_time_ms !== undefined) {
    const time = el("span", null, "meta");
    time.append(icon("clock"), el("span", formatDuration(m.execution_time_ms)));
    head.append(time);
  }
  card.append(head, renderMarkdown(data.answer));

  if (m.unsupported_numbers && m.unsupported_numbers.length) {
    const warn = el("div", null, "alert alert-warn");
    warn.append(icon("alert"), el("span", `Một số con số không tìm thấy trong nguồn, hãy tự kiểm tra: ${m.unsupported_numbers.join(", ")}`));
    card.append(warn);
  }

  const citations = data.citations || [];
  if (citations.length) {
    const sources = el("div", null, "sources");
    const title = el("div", null, "sources-title");
    title.append(el("span", "Nguồn"), el("span", citations.length, "count-pill"));
    const list = el("ol", null, "source-list");
    citations.forEach((c, i) => list.append(renderSource(c, i + 1)));
    sources.append(title, list);
    card.append(sources);
  }

  const actions = el("div", null, "bot-actions");
  const copy = button("Sao chép", "btn btn-ghost btn-sm", "copy");
  copy.addEventListener("click", () => copyText(data.answer, "Đã sao chép câu trả lời."));
  const retry = button("Hỏi lại", "btn btn-ghost btn-sm", "retry");
  retry.addEventListener("click", () => ask(turn.query, turn.scope));
  const detailsToggle = button("Chi tiết xử lý", "btn btn-ghost btn-sm details-toggle", "chevron");
  detailsToggle.setAttribute("aria-expanded", "false");
  const details = el("div", null, "details-panel");
  if (turn.trace && turn.trace.length) details.append(renderTrace(turn.trace));
  details.append(renderDetails(m));
  show(details, false);
  detailsToggle.addEventListener("click", () => {
    const open = detailsToggle.getAttribute("aria-expanded") !== "true";
    detailsToggle.setAttribute("aria-expanded", String(open));
    show(details, open);
  });
  actions.append(copy, retry, detailsToggle);
  card.append(actions, details);
  return card;
}

function renderError(turn) {
  const card = el("div", null, "bot-card");
  const alert = el("div", null, "alert alert-error");
  const body = el("div", null, "alert-body");
  body.append(el("span", turn.error));
  const retry = button("Thử lại", "btn btn-outline btn-sm", "retry");
  retry.addEventListener("click", () => ask(turn.query, turn.scope));
  body.append(retry);
  alert.append(icon("alert"), body);
  card.append(alert);
  return card;
}

function botRow(content) {
  const row = el("article", null, "msg msg-bot");
  const avatar = el("div", null, "avatar");
  avatar.append(icon("spark"));
  row.append(avatar, content);
  return row;
}

function userRow(turn) {
  const row = el("div", null, "msg msg-user");
  const wrap = el("div", null, "user-wrap");
  const chip = scopeChip(turn.scope);
  if (chip) wrap.append(chip);
  wrap.append(el("div", turn.query, "bubble"));
  row.append(wrap);
  return row;
}

// ---------- live progress while the answer is being produced (POST /rag/query/stream) ----------
const VALIDATION = {
  ok: ["done", "Kiểm tra trích dẫn", (d) => (d.insufficient ? "Không đủ bằng chứng để trả lời" : `${d.citations} nguồn hợp lệ`)],
  unsupported_numbers: ["warn", "Kiểm tra trích dẫn", () => "Một số con số không tìm thấy trong nguồn"],
  retry_citations: ["warn", "Kiểm tra trích dẫn", () => "Trích dẫn chưa hợp lệ, viết lại câu trả lời"],
  retry_numbers: ["warn", "Kiểm tra số liệu", (d) => `Không khớp nguồn: ${(d.numbers || []).join(", ")}; viết lại câu trả lời`],
  follow_up: ["warn", "Thiếu thông tin", (d) => `Tìm thêm: “${d.query}”`],
  rejected: ["warn", "Kiểm tra trích dẫn", () => "Không có trích dẫn hợp lệ, không đưa ra câu trả lời"],
};

function traceItem(step) {
  const li = el("li", null, `trace-step ${step.status}`);
  const mark = el("span", null, "trace-mark");
  if (step.status === "done") mark.append(icon("check"));
  else if (step.status === "warn") mark.append(icon("alert"));
  const body = el("div", null, "trace-body");
  const head = el("div", null, "trace-head");
  head.append(el("strong", step.title));
  if (step.ms !== undefined && step.ms !== null) head.append(el("span", formatDuration(step.ms), "trace-time"));
  body.append(head);
  if (step.detail) body.append(el("span", step.detail, "trace-detail"));
  if (step.items && step.items.length) {
    const list = el("ul", null, "trace-items");
    for (const item of step.items) list.append(el("li", item));
    body.append(list);
  }
  li.append(mark, body);
  return li;
}

function renderTrace(steps) {
  const list = el("ol", null, "trace");
  for (const step of steps) list.append(traceItem(step));
  return list;
}

// The card shown while a question is answered: steps as they happen, then the answer text as it is written.
function liveRow(onStop) {
  const card = el("div", null, "bot-card live");
  const head = el("div", null, "pending");
  const dots = el("span", null, "typing");
  dots.append(el("span"), el("span"), el("span"));
  const status = el("span", "Đang phân tích câu hỏi…", "pending-status");
  const time = el("span", "0 giây", "pending-time");
  const stop = button("Dừng", "btn btn-ghost btn-sm", "x", "Ngừng chờ câu trả lời này");
  stop.addEventListener("click", onStop);
  head.append(dots, status, time, stop);
  const list = el("ol", null, "trace");
  const answer = el("div", null, "answer-text streaming hidden");
  card.append(head, list, answer);
  const row = botRow(card);

  const started = Date.now();
  let stepStarted = started;
  const steps = []; // {title, detail, items, status, ms}
  const timer = setInterval(() => {
    time.textContent = elapsedSince(started);
  }, 1000);

  const redraw = () => list.replaceChildren(...steps.map(traceItem));
  const running = () => steps.find((s) => s.status === "running");
  const finish = (fields) => {
    const step = running();
    if (step) Object.assign(step, { status: "done", ms: Date.now() - stepStarted }, fields);
  };
  const begin = (title, label) => {
    steps.push({ title, status: "running" });
    stepStarted = Date.now();
    status.textContent = label;
  };
  begin("Phân tích câu hỏi", "Đang phân tích câu hỏi…");
  redraw();

  function handle(name, data) {
    if (name === "route") {
      const multi = data.route === "multi_hop";
      finish({
        detail: multi ? `Câu hỏi nhiều bước: tách thành ${data.sub_queries.length} truy vấn con` : "Câu hỏi đơn giản: tìm một lượt",
        items: multi ? data.sub_queries.map((q) => `“${q}”`) : [],
      });
      begin("Tìm trong tài liệu", "Đang tìm kiếm (vector + BM25, xếp hạng lại)…");
    } else if (name === "retrieve") {
      const queries = data.queries || [];
      const failed = queries.filter((q) => q.failed).length;
      finish({
        detail: `${data.total_chunks} đoạn tìm được${queries.length > 1 ? ` qua ${queries.length} lượt tìm` : ""}${failed ? ` (${failed} lượt lỗi)` : ""}`,
        items: queries.length > 1 ? queries.map((q) => `“${q.query}”: ${q.chunks} đoạn`) : [],
      });
      begin("Chọn bằng chứng", "Đang chọn đoạn bằng chứng…");
    } else if (name === "evidence") {
      const docs = data.documents || [];
      finish(
        data.chunks
          ? { detail: `${data.chunks} đoạn từ ${docs.length} tài liệu`, items: docs }
          : { detail: "Không có đoạn nào liên quan", status: "warn" },
      );
      if (!data.chunks) status.textContent = "Đang hoàn tất…";
    } else if (name === "generate") {
      finish();
      const again = steps.some((s) => s.title.startsWith("Viết câu trả lời"));
      begin(again ? "Viết lại câu trả lời" : "Viết câu trả lời", "Đang viết câu trả lời…");
      answer.replaceChildren();
      answer.classList.add("hidden");
    } else if (name === "answer_delta") {
      answer.classList.remove("hidden");
      answer.append(data.text);
      status.textContent = "Đang viết câu trả lời…";
    } else if (name === "validate") {
      finish();
      const [kind, title, describe] = VALIDATION[data.outcome] || ["done", "Kiểm tra", () => data.outcome];
      steps.push({ title, detail: describe(data), status: kind, ms: null });
      if (data.outcome === "follow_up") begin("Tìm trong tài liệu", "Đang tìm thêm thông tin…");
      else if (data.outcome.startsWith("retry")) status.textContent = "Đang viết lại câu trả lời…";
      else status.textContent = "Đang hoàn tất…";
    }
    redraw();
  }

  return {
    row,
    handle,
    steps: () => steps.map((s) => ({ ...s, status: s.status === "running" ? "done" : s.status })),
    stop: () => clearInterval(timer),
  };
}

function renderThread() {
  const messages = $("messages");
  messages.replaceChildren();
  const turns = active ? active.turns : [];
  show($("chat-empty"), turns.length === 0);
  for (const turn of turns) {
    messages.append(userRow(turn), botRow(turn.data ? renderAnswer(turn) : renderError(turn)));
  }
  if (pending && pending.conv === active) {
    show($("chat-empty"), false);
    messages.append(userRow(pending.turn), pending.row); // came back while it is still being answered
  }
}

function scrollToBottom() {
  const thread = $("thread");
  thread.scrollTop = thread.scrollHeight;
}

// ---------- asking ----------
// Refill the scope menu (keeping the choice, or selecting `selected`) and mark the box when a document is chosen
function syncScope(selected) {
  fillScopeSelect($("chat-scope"), selected);
  $("chat-scope").closest(".scope-select").classList.toggle("scoped", Boolean($("chat-scope").value));
}

function currentScope() {
  const id = $("chat-scope").value;
  if (!id) return null;
  const doc = documentById(id);
  return { document_id: id, filename: doc ? doc.filename : id };
}

function setBusy(busy) {
  asking = busy;
  $("question").disabled = busy;
  $("new-chat").disabled = busy;
  updateSend();
}

function updateSend() {
  $("ask-button").disabled = asking || !$("question").value.trim();
}

function autoResize() {
  const box = $("question");
  box.style.height = "auto";
  box.style.height = `${Math.min(box.scrollHeight, 220)}px`;
}

export async function ask(query, scope) {
  query = String(query || "").trim();
  if (asking || !query) return;
  if (scope === undefined) scope = currentScope();
  if (!active) {
    active = { id: newId(), title: titleFrom(query), createdAt: Date.now(), updatedAt: Date.now(), turns: [] };
    conversations.unshift(active);
    history.replaceState(null, "", `#/hoi-dap/${active.id}`);
  }
  const conv = active;
  const turn = { query, scope, at: Date.now() };
  const controller = new AbortController();
  const progress = liveRow(() => controller.abort());
  pending = { conv, turn, row: progress.row };
  show($("chat-empty"), false);
  $("messages").append(userRow(turn), progress.row);
  scrollToBottom();
  $("question").value = "";
  autoResize();
  setBusy(true);
  refreshHeader();

  const body = { query, enable_reranking: $("chat-rerank").checked };
  if (scope) body.document_id = scope.document_id;
  const topK = $("chat-topk").value;
  if (topK) body.top_k = Number(topK);
  try {
    // Steps and answer text arrive as they happen; a server without the stream endpoint answers 404
    let streamed = false;
    turn.data = await apiStream("/rag/query/stream", body, (name, data) => {
      streamed = true;
      const follow = nearBottom();
      progress.handle(name, data);
      if (follow) scrollToBottom();
    }, { signal: controller.signal });
    if (turn.data === null) turn.data = await api("/rag/query", { method: "POST", body });
    if (streamed) turn.trace = progress.steps();
  } catch (err) {
    turn.error = err.name === "AbortError" ? "Đã dừng. Máy chủ vẫn có thể đang xử lý câu hỏi này; hỏi lại để xem câu trả lời." : err.message;
  } finally {
    progress.stop();
    pending = null;
    setBusy(false);
  }
  conv.turns.push(turn);
  conv.updatedAt = Date.now();
  save();
  if (active === conv) {
    progress.row.replaceWith(botRow(turn.data ? renderAnswer(turn) : renderError(turn)));
    $("question").focus();
  }
}

// Keep following the stream only while the reader is at the bottom (scrolling up to read stops it)
function nearBottom() {
  const thread = $("thread");
  return thread.scrollHeight - thread.scrollTop - thread.clientHeight < 120;
}

// ---------- export ----------
function exportMarkdown(conv) {
  const lines = [`# ${conv.title}`, "", `Xuất từ VietDoc RAG lúc ${new Date().toLocaleString("vi-VN")}.`, ""];
  conv.turns.forEach((turn, n) => {
    lines.push(`## ${n + 1}. ${turn.query}`, "");
    if (turn.scope) lines.push(`_Phạm vi: ${turn.scope.filename}_`, "");
    if (turn.error) {
      lines.push(`> Lỗi: ${turn.error}`, "");
      return;
    }
    lines.push(turn.data.answer, "");
    const citations = turn.data.citations || [];
    if (citations.length) {
      lines.push("**Nguồn**", "");
      citations.forEach((c, i) => {
        lines.push(`${i + 1}. ${c.filename}${c.page ? `, trang ${c.page}` : ""}: "${cleanExcerpt(c.excerpt).slice(0, 300)}"`);
      });
      lines.push("");
    }
  });
  const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
  const link = el("a");
  link.href = URL.createObjectURL(blob);
  link.download = `${conv.title.replace(/[^\p{L}\p{N}]+/gu, "_").slice(0, 50) || "hoi_dap"}.md`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

// ---------- page ----------
export function startNewConversation(prefill, scopeId) {
  if (asking) return;
  navigate("chat");
  active = null;
  renderThread();
  renderRecent();
  refreshHeader();
  if (scopeId !== undefined) syncScope(scopeId);
  if (prefill) {
    $("question").value = prefill;
    autoResize();
    updateSend();
  }
  $("question").focus();
}

registerPage("chat", {
  section: "Không gian làm việc",
  element: $("view-chat"),
  title: () => (active ? active.title : "Cuộc trò chuyện mới"),
  enter(param) {
    const found = param ? conversations.find((c) => c.id === param) : null;
    if (!asking) active = found || (param && active && active.id === param ? active : null);
    syncScope();
    renderThread();
    renderRecent();
    scrollToBottom();
    if (!asking) $("question").focus();
  },
  actions() {
    if (!active || !active.turns.length) return [];
    const exportBtn = button("Xuất Markdown", "btn btn-outline btn-sm", "download");
    exportBtn.addEventListener("click", () => exportMarkdown(active));
    const del = button(null, "icon-btn", "trash", "Xóa cuộc trò chuyện");
    del.addEventListener("click", () => removeConversation(active));
    return [exportBtn, del];
  },
});

// ---------- events ----------
for (const text of SUGGESTIONS) {
  const b = button(null, "suggestion");
  b.append(icon("spark"), el("span", text));
  b.addEventListener("click", () => ask(text, currentScope()));
  $("suggestions").append(b);
}

$("ask-form").addEventListener("submit", (event) => {
  event.preventDefault();
  ask($("question").value);
});
$("question").addEventListener("input", () => {
  autoResize();
  updateSend();
});
$("question").addEventListener("keydown", (event) => {
  // isComposing: Vietnamese input methods (Telex/VNI) compose characters with Enter-free keystrokes
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    $("ask-form").requestSubmit();
  }
});
$("new-chat").addEventListener("click", () => startNewConversation());

const optionsBtn = $("chat-options-btn");
optionsBtn.addEventListener("click", () => {
  const open = optionsBtn.getAttribute("aria-expanded") !== "true";
  optionsBtn.setAttribute("aria-expanded", String(open));
  show($("chat-options"), open);
});
document.addEventListener("click", (event) => {
  if (!event.target.closest(".options-wrap") && optionsBtn.getAttribute("aria-expanded") === "true") {
    optionsBtn.setAttribute("aria-expanded", "false");
    show($("chat-options"), false);
  }
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && optionsBtn.getAttribute("aria-expanded") === "true") {
    optionsBtn.setAttribute("aria-expanded", "false");
    show($("chat-options"), false);
    optionsBtn.focus();
  }
});
$("chat-scope").addEventListener("change", () => syncScope());

on("documents", () => syncScope());
on("ask", ({ query, documentId }) => {
  startNewConversation(query, documentId || "");
});

registerCommand({ group: "Thao tác", label: "Cuộc trò chuyện mới", icon: "plus", keywords: "new chat hoi moi", run: () => startNewConversation() });
registerPaletteSource(() =>
  conversations.slice(0, 15).map((conv) => ({
    group: "Cuộc trò chuyện",
    label: conv.title,
    hint: relativeTime(conv.updatedAt),
    icon: "history",
    run: () => navigate("chat", conv.id),
  })),
);

export function clearHistory() {
  conversations = [];
  active = null;
  save();
  renderThread();
}

