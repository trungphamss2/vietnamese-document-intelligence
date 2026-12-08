// VietDoc RAG web UI entry point. Each page lives in its own module under js/; they all call the FastAPI
// endpoints through js/core.js, which sends the X-API-Key header kept in this tab's sessionStorage.
import { loadDocuments, on } from "./js/core.js";
import { checkServer, navigate, parseHash } from "./js/shell.js";
import "./js/chat.js";
import "./js/search.js";
import { refreshDocuments } from "./js/documents.js";
import "./js/upload.js";
import { refreshJobs } from "./js/activity.js";
import "./js/system.js";

on("key-changed", () => refreshDocuments());

// Show the page the address points at (old "#tai-lieu" links become "#/tai-lieu"), then load what every
// page uses: server status, the document list (counts, scope menus) and pending indexing jobs.
const { id, param } = parseHash();
navigate(id, param, { replace: true });
checkServer();
loadDocuments().catch(() => {}); // a 401 opens the key dialog; pages that need the list show other errors
refreshJobs();
setInterval(checkServer, 60000);
