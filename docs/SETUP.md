# Setup & Running

## Installation

### Prerequisites

- **Python**: 3.11+ (tested on Python 3.13)
- **Git**: Installed and accessible via CLI
- **Docker Desktop**: Required to run the Qdrant vector database container
- **NVIDIA GPU** *(Optional, recommended)*: NVIDIA RTX series with CUDA 12+ drivers (e.g., RTX 3050 6GB Laptop GPU)

### Clone the Repository

```powershell
git clone https://github.com/trungphamss2/vietnamese-document-intelligence.git
cd vietnamese-document-intelligence
```

### Create and Activate Virtual Environment

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux / macOS:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Install PyTorch with CUDA 12.4

To enable GPU acceleration on compatible NVIDIA cards:

```powershell
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu124
```

### Install Dependencies

```powershell
pip install --upgrade pip
pip install -r requirements.txt
```

## Qdrant with Docker

The system relies on Qdrant as its persistent vector database. You can start Qdrant using Docker Compose or Docker CLI.

### Option A: Using Docker Compose

Create or use the following `docker-compose.yml` specification in your project root or deployment folder:

```yaml
version: '3.8'

services:
  qdrant:
    image: qdrant/qdrant:v1.20.2
    container_name: qdrant
    ports:
      - "6333:6333"
      - "6334:6334"
    volumes:
      - ./qdrant_storage:/qdrant/storage:z
    restart: always
```

Start the container:

```powershell
docker compose up -d
```

### Option B: Using Docker CLI

```powershell
docker run -d `
  -p 6333:6333 `
  -p 6334:6334 `
  -v ${PWD}/qdrant_storage:/qdrant/storage:z `
  --name qdrant `
  qdrant/qdrant:v1.20.2
```

### Persistence Verification

Vector data and payload indices are written directly to `./qdrant_storage`. When the container restarts (`docker restart qdrant`), all indexed points and collection schemas survive intact without data loss.

## Run Everything with Docker Compose (CPU)

`docker-compose.yml` starts the API (built from the `Dockerfile`) and its own Qdrant:

```bash
docker compose up -d --build
docker compose logs -f api        # wait for "Model preloading finished"
```

The image is 4.5 GB on disk (1.03 GB compressed) and took 11 minutes to build on the development machine with the PyTorch layer cached. With the weights already in the volume the stack is healthy in about 20 s and loads the models in about 16 s (measured 2026-12-07).

Then open <http://127.0.0.1:8000/>. Notes:

- **CPU only.** The image installs the CPU build of PyTorch and PaddlePaddle; answers and OCR are slower than on the GPU setup below. A GPU image needs the CUDA wheels (`--build-arg TORCH_INDEX_URL=https://download.pytorch.org/whl/cu124`, plus `paddlepaddle-gpu`) and the NVIDIA Container Toolkit; it is not provided or tested.
- **Model weights are not in the image.** The first start downloads BGE-M3, the reranker and the PaddleOCR models (~5 GB) into the `models` volume; later starts reuse them.
- **Separate data.** The stack uses its own volumes (`qdrant_data`, `app_state` for BM25 and the job store) and does not touch the development Qdrant in `./qdrant_storage`. Its Qdrant port is not published. Stop the development server first if it uses port 8000, or pick another one: `API_PORT=8100 docker compose up -d`.
- **Secrets stay out of the image.** `.env` (API key, LLM key) is read when the container starts and is excluded from the build by `.dockerignore`.
- `docker compose down` stops the stack and keeps the volumes; `docker compose down -v` also deletes the indexed documents and the downloaded models.

## Running the Application

Ensure Qdrant is running, then start the FastAPI application with Uvicorn:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Web UI

Open <http://127.0.0.1:8000/> (redirects to `/ui/`). The sidebar groups the pages, lists recent conversations and shows the connection status; the top bar has the page title, page actions and a command palette (`Ctrl K` / `⌘ K`: jump to a page, a document or a conversation, or run an action). Every page has its own address, so it can be bookmarked or reloaded:

- **Hỏi đáp** (`#/hoi-dap`, one conversation: `#/hoi-dap/<id>`): chat-style questions. The question box can limit the question to one document and set reranking and the number of sources. While a question is answered, the page follows it live (`POST /rag/query/stream`): each step as it finishes (how the question was classified and split, how many passages each search found, which documents the evidence comes from, the citation check and any rewrite), then the answer text as the LLM writes it; a Stop button stops waiting. The steps stay available under the answer's processing details. Each answer shows its status (answered or insufficient evidence), the answer text (lists, tables and bold from the LLM are rendered), its sources (file, page, content type, relevance, excerpt; a click opens the document at that chunk), copy, ask again and the processing details (route, sub-queries, LLM calls, tokens, time). Conversations are kept in this browser's `localStorage` (the 40 most recent) and can be exported to Markdown or deleted; the server keeps no history and answers every question independently.
- **Tìm kiếm** (`#/tim-kiem`): hybrid search straight on the index (`POST /search/hybrid`), no LLM call and no quota used. Each hit shows its rank and score in the vector search, in BM25 and after fusion (RRF) and reranking, with the query words highlighted (accents ignored), so one can see why a passage was found. Scope, number of results and reranking can be set.
- **Tài liệu** (`#/tai-lieu`, one document: `#/tai-lieu/<document_id>`): statistics (documents, chunks, formats, jobs in progress), filter by name and format, sort, and per document: ask, search in it, delete (asks for confirmation). A document opens in a side panel with everything that was indexed for it, page by page (`GET /documents/{document_id}/chunks`), searchable: this is where to check what OCR read from a scan. Upload opens a dialog (also by dropping files anywhere on the page): several files at once, an OCR switch, and the live state of each background job.
- **Hoạt động** (`#/hoat-dong`): recent background indexing jobs (`GET /jobs`) with status, stage, queue position, duration, result or error. Refreshed every 3 s while a job is pending; the sidebar shows how many are pending on every page.
- **Tổng quan hệ thống** (`#/he-thong`): server health and version, whether the API key is required, index size, and API traffic since the server started from `GET /metrics` (calls, server errors, average and estimated p95 latency per endpoint), plus the processing pipeline.

The page is static (`app/web/`: HTML, CSS and JavaScript modules under `app/web/js/`, no build step, no external assets) and holds no data. Its files are served with `Cache-Control: no-cache`, so the browser checks for a newer version on each load (an unchanged file costs a `304 Not Modified`) and a normal reload shows a UI change; the server needs no restart for one. Light and dark themes follow the system setting and can be switched in the sidebar; on narrow screens the sidebar becomes a menu. When `API_KEY` is set, a dialog asks for the key when the server first answers 401. The key is checked against the server before it is kept (a rejected key is reported in the dialog and not stored); it is kept in the browser tab's `sessionStorage` and sent as `X-API-Key` with every request, so closing the tab forgets it. The key to type is the `API_KEY` the running server was started with: an `API_KEY` environment variable set when starting uvicorn takes precedence over the one in `.env`.

### Public Access via Cloudflare Tunnel (free, this machine must stay on)

The whole stack keeps running on this machine (GPU, Qdrant, BM25); a Cloudflare Tunnel gives it a public HTTPS address without opening a router port. Nothing is rented.

1. **Set `API_KEY` in `.env` first** (any long random string). Without it, anyone with the link can index, delete and spend the daily LLM quota.
2. Install `cloudflared` once: `winget install --id Cloudflare.cloudflared`.
3. Start Qdrant and the API (no `--reload`; bind to localhost only):

   ```bash
   .venv/Scripts/uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
   ```

4. In a second terminal, start a quick tunnel and share the printed `https://<random>.trycloudflare.com` link:

   ```bash
   cloudflared tunnel --url http://127.0.0.1:8000
   ```

Limits to know:

- The quick-tunnel address changes every time `cloudflared` restarts; see the named tunnel below for a fixed one.
- The question-path models load in the background when the server starts (`PRELOAD_MODELS_ON_STARTUP`), so the first question does not wait for them; give the server a minute after starting before sharing the link.
- Cloudflare closes a request after about 100 seconds without a response (HTTP 524). RAG answers take 10–50 s; the web UI asks through `POST /rag/query/stream`, which starts responding at once, so a slow answer is not cut off. Uploads in the web UI go through background indexing (`POST /documents/index/async`, see [API.md](API.md)): the upload returns at once and the page polls the job, so a scanned PDF that needs minutes of OCR is not cut off. Calling the synchronous `POST /documents/index` through the tunnel can still hit the limit.
- The free LLM quota (50 requests/day, ~2–4 per question) is shared by everyone using the link.
- Uploaded documents and questions reach this machine and the LLM provider: do not upload confidential documents.

#### Fixed address with a named tunnel (free, needs your own domain)

A named tunnel keeps the same address (for example `rag.<your-domain>`) across restarts. The domain must use Cloudflare's nameservers: add it to a free Cloudflare account and change the nameservers at the registrar where it was bought (this can take a few hours to apply).

```bash
cloudflared tunnel login                                   # opens the browser; pick the domain
cloudflared tunnel create vietdoc                          # prints the tunnel id, writes ~/.cloudflared/<id>.json
cloudflared tunnel route dns vietdoc rag.<your-domain>     # creates the DNS record pointing at the tunnel
```

Then create `~/.cloudflared/config.yml` (`%USERPROFILE%\.cloudflared\config.yml` on Windows):

```yaml
tunnel: <tunnel-id>
credentials-file: C:\Users\<you>\.cloudflared\<tunnel-id>.json
ingress:
  - hostname: rag.<your-domain>
    service: http://127.0.0.1:8000
  - service: http_status:404
```

and run `cloudflared tunnel run vietdoc` instead of the quick tunnel. Everything else (API key, ~100 s request limit, background indexing) is the same. These steps follow Cloudflare's documented commands; they have not been run for this project, since that needs a domain on Cloudflare.

### Access Interactive Documentation

- **Swagger UI**: <http://127.0.0.1:8000/docs>
- **ReDoc**: <http://127.0.0.1:8000/redoc>
- **OpenAPI Schema**: <http://127.0.0.1:8000/openapi.json>
