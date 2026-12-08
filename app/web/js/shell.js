// App shell: hash routing, sidebar, top bar, theme, connection status, API key dialog, confirmation dialog
// and the command palette (Ctrl+K).
import {
  $, KEY_STORAGE, api, apiKey, button, el, emit, extensionOf, fileBadge, fold, icon, on, show, state, toast,
} from "./core.js";

const THEME_STORAGE = "vietdoc-theme";
const pages = new Map(); // id -> {section, title, element, enter(params), leave(), actions()}
let current = null;

// ---------- routing ----------
// #/hoi-dap[/<conversation>] · #/tim-kiem · #/tai-lieu[/<document>] · #/hoat-dong · #/he-thong
const SLUGS = { "hoi-dap": "chat", "tim-kiem": "search", "tai-lieu": "docs", "hoat-dong": "activity", "he-thong": "system" };
const PATHS = Object.fromEntries(Object.entries(SLUGS).map(([slug, id]) => [id, slug]));

export function registerPage(id, page) {
  pages.set(id, page);
}

export function routeHref(id, param) {
  return `#/${PATHS[id]}${param ? `/${encodeURIComponent(param)}` : ""}`;
}

export function navigate(id, param, { replace = false } = {}) {
  const href = routeHref(id, param);
  if (location.hash === href) {
    render();
    return;
  }
  if (replace) {
    history.replaceState(null, "", href);
    render();
  } else {
    location.hash = href;
  }
}

export function parseHash() {
  const hash = location.hash.replace(/^#\/?/, "");
  if (hash === "tai-lieu") return { id: "docs", param: null }; // links from the first UI version
  const [slug, ...rest] = hash.split("/");
  const id = SLUGS[slug] || "chat";
  return { id, param: rest.length ? decodeURIComponent(rest.join("/")) : null };
}

function render() {
  const { id, param } = parseHash();
  const page = pages.get(id);
  if (!page) return;
  if (current && current !== page && current.leave) current.leave();
  for (const [pid, p] of pages) show(p.element, pid === id);
  document.querySelectorAll(".nav-item").forEach((item) => {
    const active = item.dataset.route === id;
    item.classList.toggle("active", active);
    if (active) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  });
  current = page;
  document.body.classList.remove("sidebar-open");
  page.enter(param);
  refreshHeader();
}

// Pages call this when their title or top-bar actions change (e.g. a conversation got its title)
export function refreshHeader() {
  if (!current) return;
  $("crumb-section").textContent = current.section;
  const title = typeof current.title === "function" ? current.title() : current.title;
  $("page-title").textContent = title;
  document.title = `${title} · VietDoc RAG`;
  $("topbar-actions").replaceChildren(...(current.actions ? current.actions() : []));
}

window.addEventListener("hashchange", render);
$("menu-button").addEventListener("click", () => document.body.classList.add("sidebar-open"));
$("sidebar-overlay").addEventListener("click", () => document.body.classList.remove("sidebar-open"));

// ---------- theme ----------
function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("theme-icon").setAttribute("href", theme === "dark" ? "#i-sun" : "#i-moon");
}

export function toggleTheme() {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  localStorage.setItem(THEME_STORAGE, next);
  applyTheme(next);
}

$("theme-toggle").addEventListener("click", toggleTheme);
applyTheme(document.documentElement.dataset.theme || "light");

// ---------- connection status (server + key) ----------
const connection = { server: "unknown", key: "unknown" };

function renderConnection() {
  let level = "warn";
  let title = "Đang kiểm tra…";
  let sub = "Máy chủ và API key";
  if (connection.server === "down") {
    level = "error";
    title = "Mất kết nối máy chủ";
    sub = "Máy chủ đang tắt hoặc mất mạng";
  } else if (connection.key === "missing") {
    title = "Cần API key";
    sub = "Bấm để nhập key";
  } else if (connection.key === "rejected") {
    level = "error";
    title = "API key không đúng";
    sub = "Bấm để nhập lại";
  } else if (connection.server === "up" && connection.key === "ok") {
    level = "ok";
    title = "Đã kết nối";
    sub = apiKey() ? "API key hợp lệ" : "Máy chủ không yêu cầu key";
  }
  $("conn-dot").className = `dot dot-${level}`;
  $("conn-title").textContent = title;
  $("conn-sub").textContent = sub;
}

export async function checkServer() {
  try {
    const response = await fetch("/health");
    connection.server = response.ok ? "up" : "down";
    if (response.ok) {
      const body = await response.json();
      $("app-version").textContent = body.version ? `v${body.version}` : "";
      emit("health", body);
    }
  } catch (_) {
    connection.server = "down";
  }
  renderConnection();
}

on("connected", () => {
  connection.key = "ok";
  connection.server = "up";
  renderConnection();
});

on("unauthorized", () => {
  const stored = apiKey();
  connection.key = stored ? "rejected" : "missing";
  renderConnection();
  if ($("key-dialog").open) return;
  openKeyDialog(stored ? "Máy chủ từ chối API key đang lưu (máy chủ có thể đã đổi key). Nhập lại key." : "");
});

// ---------- API key dialog ----------
function setKeyMessage(text, kind = "error") {
  const box = $("key-message");
  box.className = `field-message ${kind}`;
  box.replaceChildren();
  if (text) box.append(icon(kind === "error" ? "alert" : "check"), el("span", text));
  show(box, Boolean(text));
  $("api-key").setAttribute("aria-invalid", text && kind === "error" ? "true" : "false");
}

export function openKeyDialog(message) {
  const input = $("api-key");
  input.value = apiKey();
  input.type = "password";
  setKeyMessage(message || "");
  if (!$("key-dialog").open) $("key-dialog").showModal();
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
  connection.key = "missing";
  renderConnection();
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
  connection.key = "ok";
  renderConnection();
  if (result.warning) toast(result.warning, "error");
  else toast(value ? "Đã lưu API key." : "Máy chủ không yêu cầu API key.");
  emit("key-changed");
});

document.querySelectorAll("[data-close]").forEach((b) => {
  b.addEventListener("click", () => b.closest("dialog").close());
});

// Click on the backdrop closes drawers and the palette (the dialog box itself fills the rest)
for (const id of ["doc-drawer", "palette", "upload-dialog"]) {
  $(id).addEventListener("click", (event) => {
    if (event.target === $(id)) $(id).close();
  });
}

// ---------- confirmation ----------
export function confirmDialog(title, message, okLabel = "Xóa") {
  const dialog = $("confirm-dialog");
  $("confirm-title").textContent = title;
  $("confirm-message").textContent = message;
  $("confirm-ok").textContent = okLabel;
  dialog.returnValue = "";
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "ok"), { once: true });
  });
}

// ---------- sidebar counters ----------
on("documents", (docs) => {
  const count = $("nav-doc-count");
  count.textContent = docs.length;
  show(count, true);
});

on("jobs", ({ pending }) => {
  state.pendingJobs = pending;
  const count = $("nav-job-count");
  count.textContent = pending;
  show(count, pending > 0);
});

// ---------- command palette ----------
const commands = []; // {group, label, hint, icon, run, keywords}
let paletteItems = [];
let paletteIndex = 0;

export function registerCommand(command) {
  commands.push(command);
}

// Extra entries computed when the palette opens (documents, conversations)
const dynamicSources = [];
export function registerPaletteSource(source) {
  dynamicSources.push(source);
}

function paletteEntries() {
  const entries = [...commands];
  for (const source of dynamicSources) entries.push(...source());
  return entries;
}

// Accent-insensitive; "_", "-" and "." count as spaces so "hoa don" finds pdf_scan_01_hoa_don_vat.pdf
const searchable = (text) => fold(text).replace(/[_\-.]+/g, " ");

function renderPalette() {
  const words = searchable($("palette-input").value).split(/\s+/).filter(Boolean);
  const list = $("palette-list");
  list.replaceChildren();
  // Every typed word must appear; entries where they appear as whole words come first ("hoa don" ranks the
  // invoice above "Hoạt động", which only starts with those letters). The sort is stable within a rank.
  paletteItems = paletteEntries()
    .map((c) => {
      const text = searchable(`${c.label} ${c.keywords || ""} ${c.group}`);
      const tokens = new Set(text.split(/\s+/));
      const matches = words.every((word) => text.includes(word));
      return { c, matches, whole: words.filter((word) => tokens.has(word)).length };
    })
    .filter((x) => x.matches)
    .sort((a, b) => b.whole - a.whole)
    .map((x) => x.c);
  // keep each group together (one heading per group), groups ordered by their best entry
  const groupOrder = [...new Set(paletteItems.map((c) => c.group))];
  paletteItems = groupOrder.flatMap((g) => paletteItems.filter((c) => c.group === g)).slice(0, 40);
  if (paletteIndex >= paletteItems.length) paletteIndex = 0;
  let group = null;
  paletteItems.forEach((item, index) => {
    if (item.group !== group) {
      group = item.group;
      const heading = el("li", group, "palette-group");
      heading.setAttribute("role", "presentation");
      list.append(heading);
    }
    const row = el("li", null, `palette-item${index === paletteIndex ? " active" : ""}`);
    row.id = `palette-item-${index}`;
    row.setAttribute("role", "option");
    row.setAttribute("aria-selected", String(index === paletteIndex));
    const lead = item.file ? fileBadge(item.file, "xs") : icon(item.icon || "arrow-right");
    row.append(lead, el("span", item.label, "palette-label"));
    if (item.hint) row.append(el("span", item.hint, "palette-hint"));
    row.addEventListener("mousemove", () => {
      if (paletteIndex !== index) {
        paletteIndex = index;
        highlightPalette();
      }
    });
    row.addEventListener("click", () => runPalette(index));
    list.append(row);
  });
  if (!paletteItems.length) list.append(el("li", "Không có kết quả phù hợp.", "palette-empty"));
  $("palette-input").setAttribute("aria-activedescendant", paletteItems.length ? `palette-item-${paletteIndex}` : "");
}

function highlightPalette() {
  document.querySelectorAll(".palette-item").forEach((row, i) => {
    row.classList.toggle("active", i === paletteIndex);
    row.setAttribute("aria-selected", String(i === paletteIndex));
  });
  const active = $(`palette-item-${paletteIndex}`);
  if (active) active.scrollIntoView({ block: "nearest" });
  $("palette-input").setAttribute("aria-activedescendant", active ? active.id : "");
}

function runPalette(index) {
  const item = paletteItems[index];
  if (!item) return;
  $("palette").close();
  item.run();
}

export function openPalette() {
  if ($("palette").open) return;
  $("palette-input").value = "";
  paletteIndex = 0;
  renderPalette();
  $("palette").showModal();
  $("palette-input").focus();
}

$("open-palette").addEventListener("click", openPalette);
$("palette-input").addEventListener("input", () => {
  paletteIndex = 0;
  renderPalette();
});
$("palette-input").addEventListener("keydown", (event) => {
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault();
    if (!paletteItems.length) return;
    const step = event.key === "ArrowDown" ? 1 : -1;
    paletteIndex = (paletteIndex + step + paletteItems.length) % paletteItems.length;
    highlightPalette();
  } else if (event.key === "Enter" && !event.isComposing) {
    event.preventDefault();
    runPalette(paletteIndex);
  }
});

document.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    if ($("palette").open) $("palette").close();
    else openPalette();
  }
});

// Palette entries for pages and app-wide actions
const PAGE_COMMANDS = [
  ["chat", "Hỏi đáp", "chat", "hoi dap chat"],
  ["search", "Tìm kiếm", "search", "tim kiem search"],
  ["docs", "Tài liệu", "files", "tai lieu documents"],
  ["activity", "Hoạt động lập chỉ mục", "activity", "hoat dong jobs"],
  ["system", "Tổng quan hệ thống", "gauge", "he thong metrics"],
];
for (const [id, label, iconName, keywords] of PAGE_COMMANDS) {
  registerCommand({ group: "Đi tới", label, icon: iconName, keywords, run: () => navigate(id) });
}
registerCommand({ group: "Thao tác", label: "Đổi giao diện sáng/tối", icon: "moon", keywords: "theme dark light", run: toggleTheme });
registerCommand({ group: "Thao tác", label: "Nhập API key", icon: "key", keywords: "api key", run: () => openKeyDialog() });
registerCommand({
  group: "Thao tác", label: "Mở tài liệu API (Swagger)", icon: "external", keywords: "swagger docs openapi",
  run: () => window.open("/docs", "_blank", "noopener"),
});

// Re-export for pages that only need the document helpers through the shell
