---
name: rag-eval
description: Use when running, resuming or interpreting the end-to-end Agentic RAG evaluation (scripts/evaluate_rag.py) in this repo — continuing the baseline after the LLM daily quota resets, measuring a Milestone 06 feature against the baseline, or answering "how good is the RAG pipeline".
---

# Đánh giá Agentic RAG end-to-end

Bộ 47 câu trong `data/ground_truth/rag_eval_dataset.json` chạy qua toàn bộ pipeline LangGraph thật
(Qdrant + BM25 + reranker + LLM). Mỗi câu tốn ≥ 2 request LLM (nhiều hơn với `multi_hop`); `--ragas` thêm
khoảng 5 request chấm điểm cho mỗi câu có đáp án. LLM hiện là OpenRouter free: **50 request/ngày**.

## Quy trình

1. **Kiểm tra hạ tầng**
   ```bash
   curl -s localhost:6333/collections        # Qdrant phải chạy
   ```
   Script tự kiểm tra Qdrant và BM25 có cùng `chunk_id`. Nếu nó báo "out of sync" hoặc collection rỗng:
   `.venv/Scripts/python.exe scripts/index_demo_dataset.py` (~3 phút vì OCR 2 file scan).

2. **Chạy thử vài câu khi vừa đổi code hoặc model** (tốn ít quota, bắt lỗi cấu hình sớm):
   ```bash
   .venv/Scripts/python.exe scripts/evaluate_rag.py --tag smoke --ids S01,M01,U01
   ```

3. **Chạy hoặc chạy tiếp**
   ```bash
   .venv/Scripts/python.exe scripts/evaluate_rag.py --tag baseline --resume
   ```
   - Script in quota OpenRouter còn lại và ước lượng số request cần. Hết quota thì nó dừng, lưu phần đã có
     và in `[INCOMPLETE]` kèm số câu còn lại — chạy lại lệnh trên vào ngày hôm sau.
   - `--resume` bỏ qua câu đã chạy thành công, chạy lại câu lỗi, và **từ chối nếu `LLM_MODEL` khác** model
     của báo cáo cũ. Muốn đổi model thì dùng `--tag` mới và chạy lại từ đầu.
   - `--delay` (mặc định 3 s) giãn cách các câu để tránh giới hạn mỗi phút.

4. **So sánh một tính năng M06 với baseline**: bật tính năng (cờ trong `.env`), chạy với `--tag <tên>`
   (ví dụ `compression`), cùng model và cùng bộ câu. So `data/rag_eval_report_baseline.md` với
   `data/rag_eval_report_<tên>.md` theo từng nhóm.

## Đọc báo cáo

| Chỉ số | Ý nghĩa | Muốn |
| --- | --- | --- |
| False refusal rate | Câu có đáp án mà hệ thống từ chối | thấp |
| Unsupported answer rate | Câu không có đáp án mà hệ thống vẫn trả lời (nguy cơ bịa) | thấp |
| Fact recall | Tỉ lệ ý bắt buộc có trong câu trả lời (so chuỗi, thô) | cao |
| Evidence retrieved / cited | Bằng chứng đúng có trong ngữ cảnh truy xuất / trong trích dẫn | cao |
| Citation precision | Tỉ lệ trích dẫn trỏ đúng bằng chứng | cao |
| Faithfulness (RAGAS) | Ý trong câu trả lời được ngữ cảnh hỗ trợ | cao |
| Avg tokens / latency | Chi phí và độ trễ mỗi câu | thấp |

## Báo cáo kết quả cho người dùng

- Nêu **số câu đã chạy / 47** và các nhóm đã có (`simple`, `multi_hop`, `unanswerable`, `scanned`).
  Kết quả của một tập con không đại diện cho cả bộ: các câu `simple` native dễ nhất và chạy trước.
- Nêu kết quả theo từng nhóm, kèm model và ngày chạy (có trong phần đầu báo cáo).
- Câu lỗi (`Error`) do hạ tầng hoặc quota không phải câu trả lời sai: tách riêng.
- `unresolved_anchors > 0` nghĩa là anchor không khớp chunk nào (thường do chữ OCR thay đổi): sửa anchor
  trong bộ dữ liệu, không tính là lỗi truy xuất.
- Bộ câu hỏi vẫn là bản nháp chưa được người dùng duyệt; nói rõ điều đó khi công bố số liệu.
