---
paths:
  - "app/services/**"
  - "app/core/**"
---

# Quy tắc cho tầng service và core

- **Singleton dùng khóa kiểm tra hai lần** theo mẫu `get_instance()` có sẵn (`_INSTANCE_LOCK`): kiểm tra
  `None`, lấy lock, kiểm tra lại, rồi mới khởi tạo. Các service được dùng đồng thời từ threadpool của FastAPI.
- **GPU dùng chung một khóa**: embedding và reranker cùng dùng `_GPU_INFERENCE_LOCK`
  (`embedding_service.py`). Model chạy GPU mới phải dùng khóa này để không tranh VRAM 6 GB.
  PaddleOCR không thread-safe: gọi `predict` trong `_OCR_INFERENCE_LOCK` và tiêu thụ hết kết quả (`list(...)`)
  bên trong khóa.
- **Trạng thái theo request không được gắn vào singleton.** Ví dụ thống kê token LLM dùng `ContextVar`
  (`track_llm_usage()` trong `llm_service.py`), vì client LLM dùng chung giữa các request.
- **Lỗi hạ tầng phải nổi lên, không bị nuốt.** Ném exception miền trong `app/core/exceptions.py`
  (`VectorStoreError`, `EmbeddingEngineError`, `BM25Error`, `LLMClientError`, ...). Không biến lỗi Qdrant/LLM
  thành "không có kết quả" hay `insufficient_evidence` — người dùng sẽ tưởng tài liệu không chứa đáp án.
- **Không làm mất dữ liệu âm thầm**: chunker không được bỏ đoạn ngắn (gộp vào đoạn bên cạnh); file index hỏng
  được đổi tên `.corrupt` chứ không ghi đè.
- **Mọi hằng số cấu hình nằm trong `app/core/config.py`** (`Settings`, đọc từ `.env`). Setting mới phải được
  dùng thật trong code, thêm vào `.env.example` và bảng cấu hình `docs/CONFIGURATION.md`. Xóa setting không còn dùng.
- **Đường dẫn mặc định tương đối theo thư mục dự án** (`_PROJECT_ROOT`), không ghi đường dẫn tuyệt đối của
  một máy cụ thể.
- **Model Hugging Face tìm snapshot cục bộ qua `find_local_snapshot()`** (`app/core/hf_cache.py`) để chạy
  offline; chỉ chấp nhận snapshot có đủ `config.json` và file trọng số.
- Khi đổi chunker hoặc parser: chạy lại `scripts/index_demo_dataset.py` để index khớp code mới, và cân nhắc
  chạy lại benchmark (skill `refresh-benchmarks`).
