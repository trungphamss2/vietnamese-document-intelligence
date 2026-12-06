---
paths:
  - "scripts/**"
  - "data/**"
  - "app/evaluation/**"
---

# Quy tắc cho benchmark, đánh giá và dữ liệu

- **Số liệu chỉ từ lần chạy thật.** Không ước lượng, không ngoại suy, không giữ số cũ khi code đã thay đổi.
  Ghi ngày chạy vào `docs/BENCHMARKS.md` / `docs/RAG_EVALUATION.md` (và bảng Results của README nếu là số tiêu biểu). Nếu chưa chạy lại được, ghi rõ "chưa đo lại" thay vì để số cũ như số hiện tại.
- **Trước khi ghi đè báo cáo trong `data/`, sao lưu bản cũ** (vào thư mục tạm) để so sánh trước/sau.
- **Ground truth định vị bằng đoạn văn bản (anchor), không bằng số thứ tự chunk.** Số thứ tự đổi mỗi khi
  chunker thay đổi. Anchor phải khớp đúng chunk mong muốn trong file được chỉ định
  (`resolve_evidence()` trong `app/evaluation/rag_eval.py`); với file scan, anchor phải theo chữ OCR thực tế.
- **Script benchmark không được ghi đè index của ứng dụng.** Dùng collection Qdrant riêng và file BM25 tạm
  (xem `scripts/evaluate_retrieval_m04.py`). Chỉ `scripts/index_demo_dataset.py` được ghi vào
  `vietnamese_documents` và `data/bm25_index.json`, luôn từ cùng một lần chunk.
- **`data/ground_truth/rag_eval_dataset.json`**: mỗi câu có `type` (`simple`/`multi_hop`/`unanswerable`),
  `source_type`, `reference_answer`, `expected_facts` (danh sách nhóm biến thể), `evidence` (filename + anchor).
  Câu `unanswerable` không có facts/evidence. Sau khi sửa, chạy `pytest tests/test_rag_eval.py`.
- **Đánh giá RAG tốn quota LLM.** Chạy thử với `--ids` vài câu trước khi chạy cả bộ. Không đổi
  `LLM_MODEL` giữa chừng một baseline (`--resume` từ chối model khác). Báo cáo tách theo loại câu; không
  công bố kết quả của một tập con như kết quả toàn bộ.
- **`data/raw/` là dữ liệu demo tổng hợp, không chỉnh tay.** Tạo lại bằng `scripts/generate_demo_dataset.py`
  và kiểm tra bằng `scripts/validate_demo_dataset.py`.
- Script trong `scripts/` thêm `PROJECT_ROOT` vào `sys.path` rồi import từ `app`; logic có thể test được thì
  đặt trong `app/` (như `app/evaluation/`), script chỉ điều phối và in kết quả.
