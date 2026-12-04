---
paths:
  - "app/api/**"
  - "app/main.py"
  - "app/schemas/**"
---

# Quy tắc cho API (FastAPI routes và schemas)

- **Route là `def` thường, không phải `async def`.** Công việc bên trong (OCR, embedding, reranker, LLM) chặn
  CPU/GPU; FastAPI chạy route `def` trong threadpool nên event loop không bị treo. Chỉ dùng `async def` cho
  route không làm việc nặng (như `/health`).
- **Đọc file upload qua `read_upload_limited(file)`** (`app/api/uploads.py`): trả 413 khi vượt
  `MAX_FILE_SIZE_BYTES` (20 MB), 400 khi file rỗng. Không gọi `file.file.read()` trực tiếp.
- **Ánh xạ lỗi miền sang mã HTTP ngay trong route**, theo mẫu đang có:
  `UnsupportedFileTypeError` → 415, `EmptyFileError` → 400, `EncryptedDocumentError`/`CorruptedDocumentError` → 422,
  `LLMTimeoutError` → 504, `LLMClientError` → 502, lỗi hạ tầng (Qdrant, embedding) → 500.
  Lỗi miền lọt ra ngoài được `domain_error_handler` trong `app/main.py` trả 500 gọn; không để lộ stack trace.
- **Router mới phải được bảo vệ bằng API key**: thêm vào `app/main.py` với `dependencies=_protected`.
  Chỉ `/health` được để công khai.
- **Tham số Form/Query có ràng buộc** (`ge=`, `le=`) để dữ liệu sai trả 422 thay vì lỗi sâu bên trong.
  Kiểm tra `is None` thay vì truthiness khi 0 là giá trị hợp lệ (ví dụ `chunk_overlap=0`).
- **Giá trị mặc định của request lấy từ `settings`**: khai báo trường là `Optional[...] = None` rồi điền từ
  `settings` trong service, để thay đổi `.env` có tác dụng.
- **Schema response chỉ được thêm trường có mặc định**; không đổi tên/xóa trường. Cập nhật ví dụ JSON trong
  README mục 10 khi response thay đổi.
- Mỗi thay đổi route cần test qua `fastapi.testclient.TestClient`, dùng `app.dependency_overrides` để thay
  service thật bằng mock.
