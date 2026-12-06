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

## Running the Application

Ensure Qdrant is running, then start the FastAPI application with Uvicorn:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Web UI

Open <http://127.0.0.1:8000/> (redirects to `/ui/`). The page has two tabs:

- **Hỏi đáp**: ask a question, read the answer with its citations (file, page, excerpt), and expand the processing details (route, sub-queries, LLM calls, tokens, time).
- **Tài liệu**: upload and index a PDF/DOCX/XLSX, list the indexed documents with their chunk counts (`GET /documents`), and delete one.

The page is static (`app/web/`) and holds no data. When `API_KEY` is set, type the key into the field at the top: it is kept in the browser tab's `sessionStorage` and sent as `X-API-Key` with every request, so closing the tab forgets it.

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

- The quick-tunnel address changes every time `cloudflared` restarts. A fixed address (e.g. `rag.<your-domain>`) needs a domain added to a free Cloudflare account and a named tunnel.
- Cloudflare closes a request after about 100 seconds (HTTP 524). RAG answers take 10–50 s. Uploads in the web UI go through background indexing (`POST /documents/index/async`, see [API.md](API.md)): the upload returns at once and the page polls the job, so a scanned PDF that needs minutes of OCR is not cut off. Calling the synchronous `POST /documents/index` through the tunnel can still hit the limit.
- The free LLM quota (50 requests/day, ~2–4 per question) is shared by everyone using the link.
- Uploaded documents and questions reach this machine and the LLM provider: do not upload confidential documents.

### Access Interactive Documentation

- **Swagger UI**: <http://127.0.0.1:8000/docs>
- **ReDoc**: <http://127.0.0.1:8000/redoc>
- **OpenAPI Schema**: <http://127.0.0.1:8000/openapi.json>
