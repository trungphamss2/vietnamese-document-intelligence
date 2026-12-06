---
paths:
  - "tests/**"
---

# Quy tắc cho test

- **Chạy bằng Python của venv**: `.venv/Scripts/python.exe -m pytest ...`. Toàn bộ test mất ~5 phút và cần
  Qdrant chạy ở `localhost:6333` (`test_vector_store.py`, một phần `test_indexing_api.py`, `test_hybrid_search.py`).
- **Không bao giờ gọi LLM thật.** `tests/conftest.py` xóa `LLM_API_KEY` cho cả phiên test. Dùng
  `ScriptedLLMClient` (xem `tests/test_agentic_rag.py`) hoặc `OpenAICompatibleLLMClient` với
  `http_client=httpx.Client(transport=httpx.MockTransport(handler))` và `base_url` là `localhost`.
- **Cô lập dữ liệu**: Qdrant dùng collection tên ngẫu nhiên (`test_collection_<uuid>`) và xóa sau test, hoặc
  `QdrantClient(":memory:")`; BM25 dùng `storage_path` trong `tmp_path`. Không đọc/ghi collection
  `vietnamese_documents` hay `data/bm25_index.json`.
- **Service ngoài thì mock**: hybrid search dùng `MagicMock()` trả `HybridSearchResponse`; route dùng
  `app.dependency_overrides` và luôn dọn lại sau test.
- **Test hồi quy phải fail trên code lỗi.** Trước khi sửa, chạy test mới và xác nhận nó fail vì đúng lý do.
  Test pass ngay từ đầu nghĩa là nó không bắt được lỗi.
- **Kiểm tra hành vi, không kiểm tra chi tiết cài đặt**: assert trên output, mã HTTP, nội dung trả về;
  tránh assert số lần gọi hàm nội bộ trừ khi đó chính là hành vi cần bảo đảm (ví dụ "không gọi LLM khi
  không có bằng chứng").
- Test phụ thuộc thư viện tùy chọn (ragas) dùng `pytest.importorskip("ragas")`.
- Đặt test mới vào module theo chức năng (xem danh sách trong `docs/DEVELOPMENT.md`, mục Testing) và cập nhật danh sách đó cùng
  số test tổng khi thêm module mới.
