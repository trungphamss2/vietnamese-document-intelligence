// Tìm kiếm: hybrid search straight on the index (no LLM, no quota), with the ranking evidence of each hit.
import {
  $, api, breakableName, button, cleanExcerpt, copyText, decimal, el, emit, emptyState, fileBadge,
  fillScopeSelect, formatDuration, highlighted, icon, on, show,
} from "./core.js";
import { refreshHeader, registerCommand, registerPage, navigate } from "./shell.js";

const CONTENT_TYPES = { heading: "Tiêu đề", paragraph: "Đoạn văn", table: "Bảng", sheet: "Trang tính", page: "Trang" };
const EXAMPLES = ["điều khoản thanh toán", "đại diện bên A", "doanh thu thuần quý 3", "chi phí GPU"];
let last = null; // {query, scope, response}
let searching = false;

function scoreChip(label, value, title) {
  const chip = el("span", null, "rank-chip");
  chip.append(el("span", label, "rank-chip-label"), el("span", value));
  if (title) chip.title = title;
  return chip;
}

function renderResult(item, index, query) {
  const card = el("article", null, "result card");
  const head = el("div", null, "result-head");
  head.append(el("span", index + 1, "result-rank"), fileBadge(item.filename, "sm"));
  const title = el("div", null, "result-title");
  const name = el("a", null, "result-name");
  name.href = `#/tai-lieu/${encodeURIComponent(item.document_id)}`;
  name.append(breakableName(item.filename));
  name.addEventListener("click", (event) => {
    event.preventDefault();
    emit("open-document", { documentId: item.document_id, chunkId: item.chunk_id });
  });
  const meta = el("span", null, "result-meta");
  meta.textContent = [item.page ? `Trang ${item.page}` : null, CONTENT_TYPES[item.content_type] || item.content_type].filter(Boolean).join(" · ");
  title.append(name, meta);
  const score = el("div", null, "result-score");
  score.append(el("span", decimal(item.score, 3), "result-score-value"), el("span", item.rerank_score !== null && item.rerank_score !== undefined ? "điểm rerank" : "điểm RRF", "result-score-label"));
  head.append(title, score);

  const text = cleanExcerpt(item.text);
  const body = el("p", null, "result-text clamp");
  body.append(highlighted(text, query));

  const evidence = el("div", null, "rank-chips");
  evidence.append(
    scoreChip("Vector", item.dense_rank ? `#${item.dense_rank} · ${decimal(item.dense_score, 3)}` : "không có", "Hạng và độ tương đồng cosine trong tìm kiếm vector (BGE-M3)"),
    scoreChip("BM25", item.sparse_rank ? `#${item.sparse_rank} · ${decimal(item.sparse_score, 2)}` : "không có", "Hạng và điểm BM25 trong tìm kiếm từ khóa"),
    scoreChip("RRF", decimal(item.rrf_score, 4), "Điểm hợp nhất hai danh sách (Reciprocal Rank Fusion)"),
  );
  if (item.dense_rank && item.sparse_rank) evidence.append(el("span", "Khớp cả hai nhánh", "badge badge-ok"));

  const actions = el("div", null, "result-actions");
  if (text.length > 360) {
    const more = button("Xem thêm", "link-btn");
    more.addEventListener("click", () => {
      const clamped = body.classList.toggle("clamp");
      more.querySelector("span").textContent = clamped ? "Xem thêm" : "Thu gọn";
    });
    actions.append(more);
  }
  actions.append(el("span", null, "spacer"));
  const open = button("Mở trong tài liệu", "btn btn-ghost btn-sm", "file");
  open.addEventListener("click", () => emit("open-document", { documentId: item.document_id, chunkId: item.chunk_id }));
  const copy = button(null, "icon-btn", "copy", "Sao chép đoạn này");
  copy.addEventListener("click", () => copyText(text, "Đã sao chép đoạn văn bản."));
  actions.append(open, copy);

  card.append(head, body, evidence, actions);
  return card;
}

function renderSummary(response, scope, rerank) {
  const box = $("search-summary");
  box.replaceChildren();
  const parts = [
    `${response.total_results} kết quả`,
    `${response.dense_candidates_count ?? "–"} ứng viên vector`,
    `${response.sparse_candidates_count ?? "–"} ứng viên BM25`,
    `${response.fused_candidates_count ?? "–"} sau hợp nhất`,
  ];
  const text = el("span", parts.join(" · "));
  box.append(text);
  const tags = el("span", null, "summary-tags");
  tags.append(el("span", response.rerank_applied ? "Đã xếp hạng lại" : rerank ? "Không xếp hạng lại được" : "Không xếp hạng lại", `badge ${response.rerank_applied ? "badge-ok" : "badge-neutral"}`));
  if (scope) tags.append(el("span", `Trong: ${scope}`, "badge badge-neutral"));
  const time = el("span", null, "meta");
  time.append(icon("clock"), el("span", formatDuration(response.search_time_ms)));
  tags.append(time);
  box.append(tags);
  show(box, true);
}

function renderEmpty() {
  const box = $("search-results");
  const examples = el("div", null, "example-row");
  for (const text of EXAMPLES) {
    const b = button(text, "suggestion-chip", "search");
    b.addEventListener("click", () => {
      $("search-query").value = text;
      updateButton();
      runSearch();
    });
    examples.append(b);
  }
  box.replaceChildren(emptyState("search", "Tìm trong toàn bộ chỉ mục", "Nhập từ khóa hoặc một câu hỏi. Kết quả cho thấy hạng của từng đoạn trong tìm kiếm vector, BM25 và điểm xếp hạng lại.", examples));
  show($("search-summary"), false);
}

function renderSkeleton() {
  const box = $("search-results");
  box.replaceChildren();
  for (let i = 0; i < 3; i += 1) {
    const card = el("div", null, "result card loading");
    const sk = el("div", null, "skeleton");
    sk.append(el("span"), el("span"), el("span"));
    card.append(sk);
    box.append(card);
  }
}

function updateButton() {
  $("search-button").disabled = searching || !$("search-query").value.trim();
}

async function runSearch() {
  const query = $("search-query").value.trim();
  if (!query || searching) return;
  searching = true;
  updateButton();
  $("search-button").textContent = "Đang tìm…";
  renderSkeleton();
  const scopeSelect = $("search-scope");
  const scopeName = scopeSelect.value ? scopeSelect.selectedOptions[0].textContent : null;
  const rerank = $("search-rerank").checked;
  const body = { query, top_k: Number($("search-topk").value), enable_reranking: rerank };
  if (scopeSelect.value) body.document_id = scopeSelect.value;
  try {
    const response = await api("/search/hybrid", { method: "POST", body });
    last = { query, scope: scopeName, rerank, response };
    renderSummary(response, scopeName, rerank);
    const box = $("search-results");
    box.replaceChildren();
    if (!response.results.length) {
      box.append(emptyState("search", "Không tìm thấy đoạn nào", "Thử từ khóa khác, bỏ giới hạn phạm vi, hoặc kiểm tra tài liệu đã được lập chỉ mục chưa."));
    }
    response.results.forEach((item, i) => box.append(renderResult(item, i, query)));
  } catch (err) {
    const box = $("search-results");
    const alert = el("div", null, "alert alert-error");
    alert.append(icon("alert"), el("span", err.message));
    box.replaceChildren(alert);
    show($("search-summary"), false);
  } finally {
    searching = false;
    $("search-button").textContent = "Tìm kiếm";
    updateButton();
    refreshHeader();
  }
}

registerPage("search", {
  section: "Không gian làm việc",
  title: "Tìm kiếm",
  element: $("view-search"),
  enter(param) {
    fillScopeSelect($("search-scope"), param || undefined);
    if (!last && !searching) renderEmpty();
    $("search-query").focus();
  },
  actions() {
    if (!last) return [];
    const askBtn = button("Hỏi AI câu này", "btn btn-outline btn-sm", "spark");
    askBtn.addEventListener("click", () => emit("ask", { query: last.query, documentId: $("search-scope").value }));
    return [askBtn];
  },
});

$("search-form").addEventListener("submit", (event) => {
  event.preventDefault();
  runSearch();
});
$("search-query").addEventListener("input", updateButton);
on("documents", () => fillScopeSelect($("search-scope")));
on("search-in", ({ documentId }) => {
  navigate("search", documentId);
});

registerCommand({ group: "Thao tác", label: "Tìm trong chỉ mục", icon: "search", keywords: "search tim kiem", run: () => navigate("search") });
