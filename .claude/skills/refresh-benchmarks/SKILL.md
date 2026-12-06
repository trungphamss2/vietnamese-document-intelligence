---
name: refresh-benchmarks
description: Use when the OCR, layout, parser, chunker, embedding or retrieval code in this repo has changed and the benchmark numbers in docs/BENCHMARKS.md and the README Results table (OCR CER/WER, M03 semantic search, M04 hybrid retrieval) may be stale, or when asked to re-run or verify those benchmarks.
---

# Chạy lại benchmark M02–M04 và cập nhật tài liệu

Các script ghi đè báo cáo trong `data/`; `docs/BENCHMARKS.md` (và bảng Results của README) phải khớp với báo cáo mới. Không cần LLM.
Cần Qdrant chạy và GPU rảnh (đừng chạy song song với test hay script khác dùng GPU).

## Quy trình

1. **Sao lưu báo cáo cũ** để so sánh (thư mục tạm, không phải trong repo):
   ```bash
   BACKUP=$(mktemp -d) && cp data/*_report.* "$BACKUP/" && echo "$BACKUP"
   ```

2. **Chạy benchmark cần thiết** (mỗi cái vài phút; OCR ~60 s/trang trên CPU):

   | Code thay đổi | Lệnh | Báo cáo |
   | --- | --- | --- |
   | OCR, layout, parser PDF | `.venv/Scripts/python.exe scripts/evaluate_ocr.py` | `data/evaluation_report.*` |
   | Chunker, parser, embedding | `scripts/index_demo_dataset.py` rồi `scripts/evaluate_search.py` | `data/semantic_search_report.*` |
   | Chunker, BM25, hybrid, reranker | `.venv/Scripts/python.exe scripts/evaluate_retrieval_m04.py` | `data/hybrid_retrieval_report.*` |

   Trên Git Bash đặt `PYTHONIOENCODING=utf-8` để in được tiếng Việt.
   `evaluate_search.py` bỏ qua bước index nếu collection đã có dữ liệu — chạy `index_demo_dataset.py` trước
   để đo trên chunk của code hiện tại. `evaluate_retrieval_m04.py` dùng collection và BM25 tạm riêng, không
   đụng index của ứng dụng.

3. **So sánh mới và cũ** theo từng tài liệu/từng câu, không chỉ số tổng. Khi một chỉ số đổi nhiều, tìm
   nguyên nhân trước khi ghi vào README: so số chunk mỗi tài liệu, đọc chunk của tài liệu thay đổi. Nếu cần
   biết thay đổi có phải do code mới không, chạy cùng script trên bản `git archive HEAD` giải nén vào thư mục
   tạm.

4. **Kiểm tra ground truth còn đúng**: script M04 in `[WARNING] ... anchor ... matches no chunk` nếu anchor
   không còn khớp. Sửa anchor theo nội dung chunk mới (mỗi anchor phải khớp đúng một chunk của tài liệu đó).

5. **Cập nhật `docs/BENCHMARKS.md`**, bảng Results và Known Limitations trong README nếu số tiêu biểu đổi: thay số liệu, ghi ngày chạy, ghi rõ phần nào
   **không** chạy lại. Giải thích thay đổi lớn bằng nguyên nhân đã kiểm chứng ở bước 3.

## Sai lầm thường gặp

- Ghi số mới vào README mà không biết vì sao nó đổi.
- Chạy `evaluate_search.py` trên index cũ rồi coi là kết quả của code mới.
- Để README nói "đã đo lại toàn bộ" khi benchmark VRAM (`scripts/benchmark_vram.py`) chưa chạy lại.
