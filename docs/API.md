# API Reference

> **Authentication**: when `API_KEY` is set in `.env`, every endpoint below except `GET /health` requires the header `X-API-Key: <your key>` and returns `401` otherwise. With `API_KEY` unset the API is open (development default).

## `GET /health`

Verifies operational health and active environment status.

**Example Request:**

```powershell
curl.exe -X GET "http://127.0.0.1:8000/health"
```

**Example Response (HTTP 200):**

```json
{
  "status": "healthy",
  "version": "0.1.0",
  "environment": "development"
}
```

---

## `GET /metrics` *(Prometheus, M08)*

Metrics in the Prometheus text format. Needs `X-API-Key` like the other routes when `API_KEY` is set; answers `404` when `METRICS_ENABLED=false`.

| Metric | Type | Labels |
| --- | --- | --- |
| `vietdoc_http_requests_total` | counter | `method`, `route` (template such as `/jobs/{job_id}`; `/ui` for web UI files; `unmatched` for unknown paths), `status` |
| `vietdoc_http_request_duration_seconds` | histogram (0.05 s to 100 s) | `method`, `route` |
| `vietdoc_index_jobs_finished_total` | counter | `status` (`succeeded`, `failed`) |
| `vietdoc_index_job_duration_seconds` | histogram (1 s to 30 min) | none |
| `vietdoc_index_jobs_pending` | gauge | none |

Labels never carry ids, file names or query text. Prometheus scrape config with the key (Prometheus 2.55+ supports `http_headers`):

```yaml
scrape_configs:
  - job_name: vietdoc
    static_configs: [{ targets: ["127.0.0.1:8000"] }]
    http_headers:
      X-API-Key: { values: ["<API_KEY>"] }
```

---

## `POST /documents/parse`

Extracts structured text, layout metadata, and reconstructed tables from an uploaded document without storing it in the vector database.

- **Content-Type**: `multipart/form-data`
- **Parameters**:
  - `file`: Binary file (`.pdf`, `.docx`, `.xlsx`)
  - `enable_ocr` *(Query, boolean, default* `true`*)*: Enable OCR for scanned/raster pages in PDFs

**Example Request:**

```powershell
curl.exe -X POST "http://127.0.0.1:8000/documents/parse?enable_ocr=true" `
  -F "file=@data/raw/docx/docx_01_quy_che_noi_bo_doanh_nghiep.docx"
```

**Example Response (HTTP 200):**

```json
{
  "filename": "docx_01_quy_che_noi_bo_doanh_nghiep.docx",
  "file_type": "docx",
  "requires_ocr": false,
  "total_segments": 14,
  "metadata": {
    "file_size_bytes": 38718,
    "page_count": null,
    "sheet_count": null,
    "paragraph_count": 12,
    "table_count": 2,
    "extra": {
      "format": "DOCX"
    }
  },
  "segments": [
    {
      "segment_id": 1,
      "segment_type": "text",
      "page": null,
      "sheet_name": null,
      "text": "QUY CHẾ NỘI BỘ DOANH NGHIỆP VÀ CHÍNH SÁCH ĐÃI NGỘ",
      "table_data": null,
      "source": "native",
      "confidence": null,
      "bbox": null,
      "layout_type": "heading",
      "words": null,
      "metadata": {
        "char_count": 50,
        "style": "Title"
      }
    },
    {
      "segment_id": 2,
      "segment_type": "table",
      "page": null,
      "sheet_name": null,
      "text": "Khung bậc lương kỹ sư AI:\n| Cấp bậc | Mức lương cơ bản | Thưởng dự án |\n| Level 1 | 25,000,000 VND | 10% |\n| Level 2 | 40,000,000 VND | 15% |",
      "table_data": [
        ["Cấp bậc", "Mức lương cơ bản", "Thưởng dự án"],
        ["Level 1", "25,000,000 VND", "10%"],
        ["Level 2", "40,000,000 VND", "15%"]
      ],
      "source": "native",
      "confidence": null,
      "bbox": null,
      "layout_type": "table",
      "words": null,
      "metadata": {
        "row_count": 3,
        "col_count": 3
      }
    }
  ]
}
```

---

## `POST /documents/index`

Parses the document, applies intelligent chunking, computes dense embeddings using BGE-M3 (FP16), upserts vectors into Qdrant, and updates the synchronized BM25 sparse index (`data/bm25_index.json`). Re-indexing the same `document_id` automatically replaces previous entries in both indices.

- **Content-Type**: `multipart/form-data`
- **Form Parameters**:
  - `file`: Binary file (`.pdf`, `.docx`, `.xlsx`)
  - `document_id` *(Optional)*: Custom document identifier. If omitted, it is derived from the filename and a SHA-256 of the file content, so re-uploading identical bytes replaces the same document, while an edited file becomes a new document (pass the old `document_id` explicitly to replace it)
  - `enable_ocr` *(Optional, default* `true`*)*: Enable OCR for scanned pages
  - `chunk_size` *(Optional, `>= 50`)*: Override default chunk character size (HTTP 422 when invalid)
  - `chunk_overlap` *(Optional, `>= 0`)*: Override default overlap (`0` disables overlap)

**Example Request:**

```powershell
curl.exe -X POST "http://127.0.0.1:8000/documents/index" `
  -F "file=@data/raw/pdf/pdf_text_01_hop_dong_dich_vu_cntt.pdf" `
  -F "document_id=doc_hop_dong_01"
```

**Example Response (HTTP 201 Created):**

```json
{
  "document_id": "doc_hop_dong_01",
  "filename": "pdf_text_01_hop_dong_dich_vu_cntt.pdf",
  "total_segments": 18,
  "total_chunks": 12,
  "vector_dimension": 1024,
  "processing_time_ms": 1284.50,
  "collection_name": "vietnamese_documents",
  "status": "indexed"
}
```

---

## `POST /documents/index/async` *(Background Indexing, M07)*

Same form parameters and the same result as `POST /documents/index`, but the request returns at once with a job and the work runs in the background. Use it when indexing can take longer than a proxy keeps a request open: a scanned PDF needs OCR on CPU (minutes per document), while a Cloudflare tunnel cuts requests after about 100 s (HTTP 524). The web UI uses this endpoint.

- Jobs run **one at a time** in submission order, in one worker thread inside the API process (PaddleOCR is not thread-safe and the GPU is shared, so parallel jobs would not be faster).
- The file type is checked before queueing (HTTP 415); size and empty-file limits are the same as the synchronous endpoint (413, 400).
- HTTP 429 when `INDEX_JOB_MAX_PENDING` jobs are already waiting.
- Job states are saved to `INDEX_JOB_STORE_PATH` (SQLite), so `GET /jobs/{job_id}` still answers after a server restart. The uploaded file of a job is only held in memory: a job that a restart cut off (queued or running) is reported `failed` with `error.status_code` 503 and the document must be uploaded again.
- HTTP 404 when `ASYNC_INDEXING_ENABLED=False`.

**Example Request:**

```bash
curl -X POST "http://127.0.0.1:8000/documents/index/async"   -F "file=@data/raw/pdf/pdf_scan_02_bien_ban_nghiem_thu.pdf"
```

**Example Response (HTTP 202 Accepted):**

```json
{
  "job_id": "eac166dde50346bbaf8184ccea19989b",
  "filename": "pdf_scan_02_bien_ban_nghiem_thu.pdf",
  "status": "queued",
  "stage": null,
  "queue_position": 0,
  "created_at": "2026-12-06T15:04:52.373355Z",
  "started_at": null,
  "finished_at": null,
  "result": null,
  "error": null
}
```

---

## `GET /jobs/{job_id}`

State of a background indexing job. Poll it (the web UI polls every 2 s) until `status` is `succeeded` or `failed`.

| Field | Meaning |
| --- | --- |
| `status` | `queued`, `running`, `succeeded` or `failed` |
| `stage` | While running: `parsing` (includes OCR), `chunking`, `embedding`, `storing`; `done` when finished |
| `queue_position` | While queued: number of jobs ahead (`0` = next); otherwise `null` |
| `result` | When succeeded: the same object `POST /documents/index` returns |
| `error` | When failed: `{"status_code": ..., "detail": ...}`, with the HTTP status the synchronous endpoint would have returned (`415`, `400`, `422` for an unreadable or encrypted file, `500` for OCR/embedding/Qdrant/BM25 failures) |

HTTP 404 for an unknown job id: never created, dropped once `INDEX_JOB_HISTORY` newer jobs have finished, or forgotten after a restart when `INDEX_JOB_STORE_PATH` is empty.

---

## `GET /jobs`

Recent background indexing jobs, newest first: the queued and running ones plus the finished ones still kept (at most `INDEX_JOB_HISTORY`). Each item has the same fields as `GET /jobs/{job_id}`; `pending` counts the queued and running jobs. The web UI's *Hoạt động* page and its sidebar counter read it. HTTP 404 when `ASYNC_INDEXING_ENABLED` is off.

| Query parameter | Default | Meaning |
| --- | --- | --- |
| `limit` | `50` | Maximum number of jobs returned (1–500; other values answer 422) |

**Example Response (HTTP 200):**

```json
{
  "jobs": [
    {"job_id": "5f0c…", "filename": "hop_dong.pdf", "status": "running", "stage": "embedding",
     "queue_position": null, "created_at": "2026-12-08T09:12:03Z", "started_at": "2026-12-08T09:12:04Z",
     "finished_at": null, "result": null, "error": null}
  ],
  "pending": 1
}
```

---

## `POST /search/vector` *(Dense Search Baseline)*

Performs cosine semantic vector search across all indexed chunks in Qdrant.

- **Content-Type**: `application/json`
- **Body Fields**:
  - `query` *(string, required)*: Natural language search string
  - `limit` *(int, default* `5`*)*: Maximum top chunks to return
  - `document_id` *(string, optional)*: Filter search within a specific document
  - `score_threshold` *(float, optional)*: Minimum cosine similarity score threshold

**Example Request:**

```powershell
curl.exe -X POST "http://127.0.0.1:8000/search/vector" `
  -H "Content-Type: application/json" `
  -d '{
    "query": "Điều khoản bảo mật thông tin và quyền sở hữu trí tuệ phần mềm",
    "limit": 3
  }'
```

**Example Response (HTTP 200):**

```json
{
  "query": "Điều khoản bảo mật thông tin và quyền sở hữu trí tuệ phần mềm",
  "total_results": 3,
  "search_time_ms": 32.84,
  "results": [
    {
      "chunk_id": "3f6c1a52-8d4e-4b7a-9c21-5e0b7d9a4f13",
      "document_id": "doc_hop_dong_01",
      "filename": "pdf_text_01_hop_dong_dich_vu_cntt.pdf",
      "score": 0.6289,
      "page": 3,
      "content_type": "paragraph",
      "text": "ĐIỀU 6: BẢO MẬT THÔNG TIN VÀ SỞ HỮU TRÍ TUỆ\n6.1 Bên B cam kết bảo mật toàn bộ dữ liệu, mã nguồn và tài liệu kỹ thuật của Bên A. 6.2 Không bên nào được phép cung cấp dữ liệu huấn luyện hoặc kết quả trích xuất cho bất kỳ bên thứ ba nào khi chưa có sự đồng ý bằng văn bản."
    }
  ]
}
```

---

## `POST /search/hybrid`

Executes hybrid retrieval combining BGE-M3 dense vector search and BM25 sparse keyword search via Reciprocal Rank Fusion (RRF), deduplicates candidates by `chunk_id`, and optionally reranks the fused pool using `BAAI/bge-reranker-v2-m3`.

- **Content-Type**: `application/json`
- **Body Fields**:
  - `query` *(string, required)*: Natural language or keyword search query
  - `top_k` *(int, default* `5`*)*: Final number of ranked results to return (`1..100`)
  - `candidate_limit` *(int, default* `20`*)*: Number of candidates retrieved from each branch before fusion (`2..200`)
  - `document_id` *(string, optional)*: Filter candidates to a specific document
  - `enable_reranking` *(bool, default* `true`*)*: Enable `BAAI/bge-reranker-v2-m3` Cross-Encoder reranking
  - `rrf_k` *(int, optional, default* `60`*)*: RRF smoothing constant (`1..200`)
  - `dense_weight` *(float, optional, default* `1.0`*)*: Dense rank weight in RRF
  - `sparse_weight` *(float, optional, default* `1.0`*)*: BM25 sparse rank weight in RRF
  - `score_threshold` *(float, optional)*: Minimum final `score` threshold

**Example Request:**

```powershell
curl.exe -X POST "http://127.0.0.1:8000/search/hybrid" `
  -H "Content-Type: application/json" `
  -d '{
    "query": "Mã số thuế và tổng tiền thanh toán hóa đơn VAT",
    "top_k": 5,
    "candidate_limit": 20,
    "document_id": null,
    "enable_reranking": true
  }'
```

**Example Response (HTTP 200):**

```json
{
  "query": "Mã số thuế và tổng tiền thanh toán hóa đơn VAT",
  "total_results": 5,
  "dense_candidates_count": 20,
  "sparse_candidates_count": 20,
  "fused_candidates_count": 31,
  "rerank_applied": true,
  "search_time_ms": 313.80,
  "results": [
    {
      "chunk_id": "a91d27c4-60b3-4e58-8f0a-2c7e41d5b869",
      "document_id": "doc_hoa_don_vat",
      "filename": "pdf_scan_01_hoa_don_vat.pdf",
      "page": 1,
      "content_type": "paragraph",
      "text": "HÓA ĐƠN GIÁ TRỊ GIA TĂNG ... Mã số thuế: 0312345678 ...",
      "score": 0.9412,
      "rrf_score": 0.0325,
      "dense_rank": 2,
      "dense_score": 0.6541,
      "sparse_rank": 1,
      "sparse_score": 14.8205,
      "rerank_score": 0.9412,
      "metadata": {
        "chunk_index": 1
      }
    }
  ]
}
```

**Response Schema Notes**: Each `HybridSearchResultItem` exposes `rrf_score`, `rerank_score` (`null` when `enable_reranking=false`), `dense_rank`, `dense_score`, `sparse_rank`, and `sparse_score`, while `score` reflects the final ranking score (`rerank_score` if reranked, otherwise `rrf_score`).

---

## `POST /rag/query`

Executes the Milestone 05 LangGraph Agentic RAG pipeline: routes simple vs multi-hop queries, invokes M04 Hybrid Search across sub-queries, deduplicates evidence chunks, generates a strictly grounded Vietnamese answer using the configured OpenAI-compatible or local vLLM model, and validates source citations.

- **Content-Type**: `application/json`
- **Body Fields**:
  - `query` *(string, required)*: User question in Vietnamese or English
  - `top_k` *(int, default* `5`*)*: Maximum chunks retrieved per sub-query (`1..20`)
  - `candidate_limit` *(int, default* `20`*)*: Per-retriever candidates before fusion (`2..100`)
  - `document_id` *(string, optional)*: Restrict retrieval to a single `document_id`
  - `enable_reranking` *(bool, default* `true`*)*: Enable `BAAI/bge-reranker-v2-m3` during tool retrieval
  - `max_iterations` *(int, optional)*: Override maximum multi-hop retrieval iterations (`1..5`)

**Example Request:**

```powershell
curl.exe -X POST "http://127.0.0.1:8000/rag/query" `
  -H "Content-Type: application/json" `
  -d '{
    "query": "Đối chiếu mức lương Level 2 trong quy chế nội bộ và ngân sách nâng cấp GPU trong đề xuất dự án RAG?",
    "top_k": 5,
    "candidate_limit": 20,
    "enable_reranking": true
  }'
```

**Example Response (HTTP 200):**

```json
{
  "query": "Đối chiếu mức lương Level 2 trong quy chế nội bộ và ngân sách nâng cấp GPU trong đề xuất dự án RAG?",
  "answer": "Theo Quy chế nội bộ, mức lương cơ bản cho Level 2 là 40,000,000 VND với thưởng dự án 15%. Trong Đề xuất dự án RAG, ngân sách nâng cấp máy chủ GPU được đề xuất là 120,000,000 VND.",
  "citations": [
    {
      "chunk_id": "7be04f3d-1a95-42c6-b3d8-90f6e5a2c471",
      "document_id": "doc_quy_che",
      "filename": "docx_01_quy_che_noi_bo_doanh_nghiep.docx",
      "page": null,
      "content_type": "table",
      "score": 0.9412,
      "excerpt": "| Level 2 | 40,000,000 VND | 15% |"
    },
    {
      "chunk_id": "c2850e7a-4f1d-4936-a6b0-3d98f17e0b25",
      "document_id": "doc_de_xuat_rag",
      "filename": "docx_02_de_xuat_du_an_rag.docx",
      "page": null,
      "content_type": "table",
      "score": 0.8920,
      "excerpt": "Ngân sách đề xuất nâng cấp máy chủ GPU: 120,000,000 VND."
    }
  ],
  "insufficient_evidence": false,
  "status": "answered",
  "metadata": {
    "route": "multi_hop",
    "sub_queries": [
      "Mức lương Level 2 trong quy chế nội bộ doanh nghiệp",
      "Ngân sách nâng cấp GPU trong đề xuất dự án RAG"
    ],
    "iterations": 1,
    "tool_calls": 2,
    "total_retrieved_chunks": 6,
    "unique_evidence_chunks": 4,
    "model": "gpt-4o-mini",
    "insufficient_evidence": false,
    "validation_passed": true,
    "execution_time_ms": 1420.55,
    "llm_calls": 2,
    "prompt_tokens": 2310,
    "completion_tokens": 185,
    "total_tokens": 2495,
    "evidence_chars": 3120,
    "compressed_evidence_chars": null,
    "unsupported_numbers": null
  }
}
```

`llm_calls` counts the chat completions made for the query (router + generation, plus retries and follow-up hops). The token fields are the provider-reported `usage` totals and are `null` when the provider does not report usage. `evidence_chars` is the size of the retrieved evidence text; `compressed_evidence_chars` is what was actually sent to the LLM when contextual compression is enabled (`null` when it is off). `unsupported_numbers` lists numbers of the answer that the numeric guardrail could not find in the cited evidence (`[]` when all were found, `null` when the guardrail is off or the query was refused); a non-empty list also sets `validation_passed` to `false`.

**Error Responses**: Returns `400` for blank queries, `422` for empty/invalid JSON payloads, `502` on upstream LLM provider errors, and `504` on LLM timeouts. Private chain-of-thought is never exposed.

---

## `POST /rag/query/stream` *(Server-Sent Events)*

The same request body and the same answer as `POST /rag/query`, sent as a `text/event-stream` while the workflow runs, so a client can show progress instead of waiting 10–50 s for one response. The first bytes leave at once, which also keeps a slow answer under Cloudflare's ~100 s limit for the first response byte. Needs the API key like every route; HTTP 404 when `RAG_STREAMING_ENABLED` is off. A blank query answers `400` and an invalid body `422` before the stream starts.

Each event is `event: <name>` and one `data:` line of JSON. A `: keep-alive` comment line is sent after 15 s without an event.

| Event | Data | When |
| --- | --- | --- |
| `start` | `{"query": ...}` | At once |
| `route` | `{"route": "simple" \| "multi_hop", "sub_queries": [...]}` | The question was classified (and split) |
| `retrieve` | `{"iteration": 1, "queries": [{"query": ..., "chunks": 10}], "total_chunks": 18}` | A round of hybrid searches finished (`"failed": true` on a query whose search failed) |
| `evidence` | `{"chunks": 8, "documents": ["hop_dong.pdf", ...]}` | Evidence deduplicated; `chunks: 0` means the answer will be "insufficient evidence" |
| `generate` | `{}` | An answer generation starts. Text from an earlier `answer_delta` is void from here: the answer is being written again |
| `answer_delta` | `{"text": ...}` | The next piece of the answer text while the LLM writes it (only with `RAG_STREAM_ANSWER_TOKENS`) |
| `validate` | `{"outcome": ..., ...}` | Citations checked: `ok` (with `citations`, `insufficient`), `unsupported_numbers`, `retry_citations`, `retry_numbers` (with `numbers`), `follow_up` (with `query`: a further search follows), `rejected` (no valid citation: the answer is replaced by the insufficient-evidence message) |
| `result` | The `POST /rag/query` response body | Last event on success. The final `answer` can differ from the streamed text (see `rejected`) |
| `error` | `{"status_code": 502, "detail": ...}` | Last event on failure, with the status `/rag/query` would have answered (`502` provider error, `504` timeout, `500` other) |

```text
event: start
data: {"query": "Thời hạn hợp đồng CNTT là bao lâu?"}

event: route
data: {"route": "simple", "sub_queries": ["Thời hạn hợp đồng CNTT là bao lâu?"]}

event: answer_delta
data: {"text": "Thời hạn hợp đồng là "}

event: result
data: {"query": "...", "answer": "Thời hạn hợp đồng là 12 tháng kể từ ngày ký.", "citations": [...], "status": "answered", "metadata": {...}}
```

A browser reads it with `fetch()` and `response.body` (the web UI does), since `EventSource` cannot send the `X-API-Key` header. Closing the connection stops the events, not the query: the LLM calls already started finish on the server.

---

## `GET /documents`

Lists the documents currently available to search and RAG, with their chunk counts (read from the BM25 index, which holds the same chunks as Qdrant). Used by the web UI.

**Example Response (HTTP 200):**

```json
{
  "total_documents": 2,
  "documents": [
    {"document_id": "doc_hop_dong_01", "filename": "hop_dong.pdf", "chunks": 12},
    {"document_id": "doc_ngan_sach_01", "filename": "ngan_sach.xlsx", "chunks": 5}
  ]
}
```

---

## `GET /documents/{document_id}/chunks`

Everything the index holds for one document, in reading order: the text search and RAG actually see (OCR text for scanned pages, tables flattened to rows). The web UI shows it in the document panel, which is how a user checks what OCR read. Read from the BM25 index, which holds the same chunks as Qdrant.

`pages` is the number of distinct pages the chunks come from (`null` for formats without pages, such as DOCX and XLSX). HTTP 404 for a document that is not indexed, and for every document when `DOCUMENT_CHUNKS_API_ENABLED` is off.

**Example Response (HTTP 200):**

```json
{
  "document_id": "doc_hop_dong_01",
  "filename": "hop_dong.pdf",
  "total_chunks": 12,
  "pages": 3,
  "chunks": [
    {"chunk_id": "82ef4059-…", "chunk_index": 0, "page": 1, "content_type": "heading",
     "text": "HỢP ĐỒNG CUNG CẤP DỊCH VỤ", "token_count": 6}
  ]
}
```

---

## `DELETE /documents/{document_id}`

Deletes all points and indexed payloads associated with the given `document_id` from both Qdrant and the synchronized BM25 index.

**Example Request:**

```powershell
curl.exe -X DELETE "http://127.0.0.1:8000/documents/doc_hop_dong_01"
```

**Example Response (HTTP 200):**

```json
{
  "document_id": "doc_hop_dong_01",
  "status": "deleted",
  "deleted_points": 12
}
```
