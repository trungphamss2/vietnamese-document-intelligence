# CLAUDE.md — Vietnamese Document Intelligence & RAG

Hướng dẫn cho AI coding assistant khi làm việc trong repo này. Quy tắc chi tiết theo từng khu vực code nằm
trong `.claude/rules/` (tự nạp khi làm việc với file tương ứng); quy trình lặp lại nằm trong `.claude/skills/`.

## Dự án

Pipeline đọc tài liệu tiếng Việt (PDF/DOCX/XLSX, cả bản scan) → chunk → BGE-M3 + Qdrant + BM25 → hybrid
search + reranker → Agentic RAG (LangGraph) trả lời có trích dẫn. M01–M09 hoàn thành (M06: nén ngữ cảnh và
guardrail tắt mặc định, chưa đo với LLM thật; M08: Docker CPU, `/metrics`, CI). Việc để sau: `docs/ROADMAP.md`, mục Future work. Tóm tắt và bảng kết quả: `README.md`; chi tiết trong `docs/` (bảng thư mục bên dưới).

| Thư mục | Nội dung |
| --- | --- |
| `app/api/` | FastAPI routes, upload giới hạn kích thước, API key (`security.py`) |
| `app/services/` | parser, OCR, layout, chunker, embedding, vector store, BM25, hybrid search, reranker, LLM, LangGraph |
| `app/evaluation/` | Bộ đánh giá RAG (chấm điểm tất định + RAGAS tùy chọn) |
| `app/core/` | `config.py` (mọi setting), `exceptions.py` (exception miền) |
| `scripts/` | benchmark, đánh giá, index dữ liệu demo |
| `data/raw/` | 10 tài liệu demo tổng hợp; `data/ground_truth/` ground truth OCR + bộ 47 câu hỏi RAG |
| `app/web/` | Giao diện web tĩnh phục vụ tại `/ui` (M09) |
| `docs/` | `SETUP` (cài đặt, Docker, chạy, Cloudflare Tunnel), `CONFIGURATION` (.env), `API`, `BENCHMARKS` (OCR, M03, M04), `RAG_EVALUATION` (M06), `DEVELOPMENT` (cấu trúc, test), `ROADMAP` |

## Lệnh thường dùng (Windows, Git Bash)

```bash
.venv/Scripts/python.exe -m pytest -q                      # toàn bộ test (~5 phút, cần Qdrant)
.venv/Scripts/python.exe -m pytest tests/test_x.py -q      # một module
.venv/Scripts/python.exe -m pyflakes app scripts tests     # lint
.venv/Scripts/uvicorn.exe app.main:app --reload             # chạy API, docs tại /docs
curl -s localhost:6333/collections                         # Qdrant có chạy không (Docker, xem docs/SETUP.md)
.venv/Scripts/python.exe scripts/index_demo_dataset.py      # index lại 10 tài liệu demo (Qdrant + BM25)
VIETDOC_TESTS_WITHOUT_MODELS=1 .venv/Scripts/python.exe -m pytest -q   # như CI: bỏ qua test cần trọng số model
API_PORT=8100 docker compose up -d --build                 # stack Docker CPU (Qdrant riêng, không đụng ./qdrant_storage)
```

Luôn dùng Python trong `.venv` (Python 3.13). Python hệ thống không có các thư viện của dự án.

## Quy tắc bắt buộc

1. **Bằng chứng trước khi khẳng định.** Chỉ nói "đã sửa", "test pass", "benchmark đạt X" sau khi đã chạy lệnh
   và đọc kết quả trong phiên này. Số liệu trong README và `docs/` phải đến từ một lần chạy thật, ghi rõ ngày.
2. **Sửa lỗi = test hồi quy trước.** Viết test tái hiện lỗi, thấy nó fail, rồi mới sửa. Chạy lại toàn bộ test
   trước khi báo xong.
3. **Không dùng LLM thật trong test.** `tests/conftest.py` xóa `LLM_API_KEY`; dùng client giả
   (`ScriptedLLMClient`) hoặc `httpx.MockTransport`. Gọi LLM thật tốn quota và gửi dữ liệu ra ngoài.
4. **Không phá dữ liệu thật.** Test dùng collection Qdrant tên ngẫu nhiên và BM25 trong `tmp_path`. Không ghi
   vào collection `vietnamese_documents` hay `data/bm25_index.json` ngoài `scripts/index_demo_dataset.py`.
5. **Giữ tương thích API.** Trường mới trong response phải có giá trị mặc định (thường là `None`); không đổi
   tên hay xóa trường đang có. Tính năng mới có cờ bật/tắt trong `app/core/config.py`.
6. **Không commit, push, hay sửa `.env`** trừ khi người dùng yêu cầu. Không đưa key/bí mật vào code, log, test.
7. **Cập nhật tài liệu** khi đổi hành vi API, setting, lệnh chạy hoặc số liệu benchmark: chi tiết vào file
   tương ứng trong `docs/`; README chỉ giữ tóm tắt (bảng Results, Project Status) nên chỉ sửa khi số tiêu biểu
   hay trạng thái milestone đổi.

## Cạm bẫy đã gặp

- `chunk_id` là UUID ngẫu nhiên: chunk lại cùng tài liệu sẽ ra ID mới. Qdrant và BM25 phải được index từ
  **cùng một lần chunk**, nếu không hybrid search ghép sai. Kiểm tra: `scripts/evaluate_rag.py` từ chối chạy
  khi hai index lệch.
- `document_id` mặc định là hash nội dung file (`document_id_from_content`); file sửa nội dung = tài liệu mới.
- OCR chạy CPU ~60 s/trang. Thứ tự đọc: bảng có ô trái/phải từng làm trang bị nhận nhầm là 2 cột và đẩy các
  dòng rộng xuống cuối (CER 66% → 17% sau khi sửa ngày 2026-12-06). Đổi `layout_processor.py` thì đo lại bằng
  `scripts/evaluate_ocr.py` và index lại.
- Git Bash: heredoc có thể làm hỏng `\n`, `\b` trong regex Python — sửa code bằng công cụ Edit, không qua heredoc.
  Ký tự vô hình trong JS (soft hyphen U+00AD…) viết bằng `String.fromCharCode(0xad)`: escape `­` từng bị
  công cụ sửa file đổi thành ký tự thật hoặc `\\u00ad`.
- Web UI (`/ui`) phục vụ với `Cache-Control: no-cache` (`app/api/static_files.py`). Thiếu header này, trình duyệt
  từng giữ `style.css` cũ cạnh `index.html` mới → trang vỡ (2026-12-07). Kiểm tra thay đổi UI bằng trình duyệt
  **đã có bản cũ trong cache**, không chỉ profile mới.
- curl trong Git Bash: JSON tiếng Việt truyền thẳng bằng `-d '...'` bị đổi mã → server trả 400 "error parsing
  the body". Ghi body ra file UTF-8 rồi gửi `--data-binary @file`.
- Repo dùng CRLF (`core.autocrlf=true`); cảnh báo "LF will be replaced by CRLF" là bình thường.
- LLM hiện dùng OpenRouter free (50 request/ngày). Script đánh giá có `--resume`; hết quota thì dừng, không thử lại.
