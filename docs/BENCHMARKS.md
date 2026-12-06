# Benchmarks

> **Note**: the OCR, semantic search and hybrid retrieval figures below were re-measured on 2026-12-06 after the OCR reading-order fix, against Docker Qdrant on an RTX 3050 6GB Laptop GPU. The VRAM/latency grid was not re-run and still reflects the Milestone 03 measurements. The RAG baseline ([RAG_EVALUATION.md](RAG_EVALUATION.md)) was measured on the index built before the reading-order fix.

## Demo Dataset & Ground Truth

> [!NOTE] 💡
> Synthetic Dataset Disclosure: All 10 documents in data/raw/ are synthetic business documents created specifically for testing and benchmark reproducibility. They contain no confidential, proprietary, or personal enterprise data.

| ID | File Path | Format | Pages/Sheets | Structure & Key Characteristics | Ground Truth |
| --- | --- | --- | --- | --- | --- |
| **DOC-01** | `data/raw/pdf/pdf_text_01_hop_dong_dich_vu_cntt.pdf` | PDF | 3 Pages | Native text layer, synthetic IT contract, 7 legal clauses, signature blocks | None |
| **DOC-02** | `data/raw/pdf/pdf_text_02_bao_cao_tai_chinh_quy.pdf` | PDF | 3 Pages | Native text layer, synthetic quarterly report, 10x4 bordered data table | None |
| **DOC-03** | `data/raw/pdf/pdf_scan_01_hoa_don_vat.pdf` | PDF | 1 Page | 100% scanned raster image (150 DPI), synthetic VAT invoice, itemized table | `pdf_scan_01_hoa_don_vat.txt` |
| **DOC-04** | `data/raw/pdf/pdf_scan_02_bien_ban_nghiem_thu.pdf` | PDF | 1 Page | 100% scanned raster image (150 DPI), synthetic handover record, red seal | `pdf_scan_02_bien_ban_nghiem_thu.txt` |
| **DOC-05** | `data/raw/docx/docx_01_quy_che_noi_bo_doanh_nghiep.docx` | DOCX | \- | 3 heading levels, hybrid policy paragraphs, 2 salary/reward tables | None |
| **DOC-06** | `data/raw/docx/docx_02_de_xuat_du_an_rag.docx` | DOCX | \- | Synthetic proposal, 5-milestone roadmap table, GPU budget table | None |
| **DOC-07** | `data/raw/xlsx/xlsx_01_ke_hoach_ngan_sach_2026.xlsx` | XLSX | 3 Sheets | Financial budget workbook (`TongQuanNganSach`, `ChiTietChiPhiQuy1`), dates, nulls | None |
| **DOC-08** | `data/raw/xlsx/xlsx_02_quan_ly_nhan_su_va_du_an.xlsx` | XLSX | 3 Sheets | Synthetic HR workbook (`DanhSachNhanSu`, `PhanCongDuAn`), dates, nulls | None |
| **DOC-09** | `data/raw/pdf/pdf_complex_01_bang_gia_dich_vu_cloud.pdf` | PDF | 2 Pages | Multi-tier catalog (Starter, Pro, Enterprise), add-on service table | None |
| **DOC-10** | `data/raw/pdf/pdf_complex_02_ban_tin_cong_nghe_hai_cot.pdf` | PDF | 2 Pages | 2-column parallel layout separated by vertical rule, banner header, summary table | None |

To validate dataset integrity and format constraints:

```powershell
python scripts/validate_demo_dataset.py
```

## Vietnamese OCR Benchmark (Milestone 02)

Evaluated against synthetic scanned documents with character-level and word-level ground truth using Levenshtein distance:

| Metric | Result | Target / Standard | Interpretation |
| --- | --- | --- | --- |
| **OCR Pipeline Success Rate** | **100.0%** (2/2 scanned PDFs) | 100.0% | Pipeline stability (all pages routed & processed without crashing) |
| **Average Confidence Score** | **0.9804** (0.9813 / 0.9794 per document) |  | Model certainty across detected text lines |
| **Character Error Rate (CER)** | **17.47%** |  | Objective character-level error against the ground-truth text, which also penalises reading-order differences (analyzed below) |
| **Word Error Rate (WER)** | **57.79%** |  | Word-level error against the ground-truth text (analyzed below) |
| **Average Latency per Page** | **277.7s** on 2026-12-06 (60.4s on 2026-12-03; CPU inference) | Informational | CPU execution time on Windows Python 3.13; the 2026-12-06 run was much slower for a reason not investigated (accuracy is unaffected) |

> [!IMPORTANT] 📌
> **Reading-order fix (2026-12-06).** Per document: `pdf_scan_01_hoa_don_vat.pdf` CER 76.6% → **19.1%**, WER 107.6% → **64.9%**; `pdf_scan_02_bien_ban_nghiem_thu.pdf` CER 54.4% → **16.1%**, WER 84.4% → **53.2%** (lower-cased, whitespace-normalised, same OCR output laid out by the old and the new code). The table cells of both pages (left and right cells of the same rows) made the page look like two columns of text, and every full-width line between them (the invoice title, the buyer block, the party lines of the minutes) was moved below the "columns". In the minutes this put `Đại diện: Ông Nguyễn Văn Nam` under `BÊN B` and `Cán bộ phụ trách: Ông Đỗ Minh Tuấn` right after `BÊN A`, so an LLM read the wrong representative (RAG question `M09`, see [RAG_EVALUATION.md](RAG_EVALUATION.md)). The layout now cuts a two-column page into horizontal bands at full-width lines, keeps those lines in place, and reads a band column by column only when it is prose; bands of table cells are read row by row, and single-column pages are unchanged. The figures return to the 2026-11-20 level (CER 17.47% / WER 57.79%), measured before the layout changes that introduced the regression. The remaining error is mostly missing diacritics in recognised text (e.g. `Tiêu chun k thut`) and tables rendered as Markdown rows.

*Reference:* `data/evaluation_report.json`

---

## RTX 3050 6GB VRAM & Latency Benchmark (Milestone 03)

Benchmarked on **NVIDIA GeForce RTX 3050 6GB Laptop GPU** (CUDA 12.4, Driver 577.05) using **BAAI/bge-m3** with FP16 half-precision:

| Batch Size | Sequence Length | Latency (ms) | Throughput (smp/s) | Active Tensor VRAM | Peak Reserved VRAM | Available Headroom | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 256 | 39.5 | 25.3 | 1,091.2 MB | 2,102.0 MB | 4,041.5 MB | **PASS** |
| 2 | 256 | 46.2 | 43.3 | 1,091.2 MB | 2,104.0 MB | 4,039.5 MB | **PASS** |
| 4 | 256 | 70.3 | 56.9 | 1,091.2 MB | 2,100.0 MB | 4,043.5 MB | **PASS** |
| 8 | 256 | 119.2 | 67.1 | 1,091.2 MB | 2,100.0 MB | 4,043.5 MB | **PASS** |
| 1 | 512 | 53.4 | 18.7 | 1,091.2 MB | 2,104.0 MB | 4,039.5 MB | **PASS** |
| 2 | 512 | 74.3 | 26.9 | 1,091.2 MB | 2,100.0 MB | 4,043.5 MB | **PASS** |
| **4** *(Recommended)* | **512** | **125.7** | **31.8** | **1,091.2 MB** | **2,100.0 MB** | **4,043.5 MB** | **PASS** |
| 8 | 512 | 225.2 | 35.5 | 1,091.2 MB | 2,100.0 MB | 4,043.5 MB | **PASS** |
| 1 | 1024 | 76.7 | 13.0 | 1,091.2 MB | 2,100.0 MB | 4,043.5 MB | **PASS** |
| 2 | 1024 | 132.9 | 15.1 | 1,091.2 MB | 2,100.0 MB | 4,043.5 MB | **PASS** |
| 4 | 1024 | 246.0 | 16.3 | 1,091.2 MB | 2,100.0 MB | 4,043.5 MB | **PASS** |
| 8 | 1024 | 476.5 | 16.8 | 1,267.3 MB | 2,100.0 MB | 4,043.5 MB | **PASS** |

### Numerical Consistency Check (FP16 CUDA vs FP32 CPU):

- **Average Cosine Similarity**: `0.999999` (Target $\ge 0.999$)
- **Minimum Cosine Similarity**: `0.999999`
- **Max Absolute Difference**: `0.000315`
- **OOM Events**: **0** (100% stability across all 12 grid points)
- **VRAM Headroom**: Maintained $\ge 4.0\text{ GB}$ headroom on a 6GB GPU.

*Reference:* `data/vram_benchmark_report.json`

---

## Semantic Search Retrieval Benchmark (Milestone 03)

Evaluated across the 10 pre-indexed synthetic demo documents (101 chunks in Qdrant) using domain-specific Vietnamese queries. The 16-query benchmark (re-run on 2026-12-06 after the OCR reading-order fix and re-index) recorded in `data/semantic_search_report.json` yielded the following metrics:

| Retrieval Metric | Verified Result (16 Queries) | Before the fix (2026-12-03) | Status |
| --- | --- | --- | --- |
| **Top-1 Retrieval Accuracy** | **62.50%** (10/16 queries) | 68.75% (11/16) | Analyzed below |
| **Top-3 Retrieval Accuracy** | **87.50%** (14/16 queries) | 93.75% (15/16) | Analyzed below |
| **Average Top-1 Similarity Score** | **0.6150** | 0.6172 | **PASS** |
| **Average Search Latency** | **91.0 ms** (one 462 ms first query) | 42.6 ms | **PASS** |

*Analysis of Retrieval Gaps*: Pure dense cosine similarity cross-retrieves semantically related documents. Top-1 misses are `Q04` (financial-risk query answered by the AI proposal DOCX), `Q07` (handover minutes query answered by the budget XLSX), `Q08`, `Q12`, `Q13`, and `Q16`; `Q07` and `Q08` also miss the Top-3. `Q08` (technical criteria and the signatures of both parties) is the only change from the previous run: it used to match the scrambled chunk that mixed the two parties' lines of the scanned minutes, which no longer exists after the reading-order fix, and dense search alone now ranks two contract chunks above the minutes. This confirms the necessity of **Milestone 04 (Hybrid Search with BM25 and Cross-Encoder Reranking)**, which reaches 93.75% Top-1 on the same 16 queries (see below).

The benchmark runner in `scripts/evaluate_search.py` covers all 10 synthetic documents (DOC-01 to DOC-10) with 16 queries. Results are reported strictly from verified runs on disk without extrapolation.

*Reference:* `data/semantic_search_report.md`

---

## Hybrid Retrieval & Reranking Benchmark (Milestone 04)

Evaluated using the 16 Vietnamese benchmark queries over the 10 synthetic documents (101 chunks), with `K=5`, `candidate_limit=20`, and `rrf_k=60`. Re-run on 2026-12-06 after the OCR reading-order fix (OCR section above), which changed the chunks of the two scanned documents:

| Method | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Top-1 Accuracy | Top-3 Accuracy | Avg Latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 50.52% | 32.50% | 0.6844 | 0.5258 | 68.75% | 75.00% | 0.4 ms |
| Dense | 58.59% | 41.25% | 0.6979 | 0.5896 | 62.50% | 87.50% | 37.1 ms |
| Hybrid RRF | 56.77% | 37.50% | 0.7500 | 0.5857 | 68.75% | 81.25% | 39.9 ms |
| Hybrid + Reranker | 60.94% | 42.50% | 0.8750 | 0.6661 | 93.75% | 93.75% | 244.9 ms |

Compared with the run before the fix (2026-12-03), the configuration the pipeline uses (Hybrid + Reranker) gains Recall@5 (58.85% → 60.94%) and nDCG@5 (0.6476 → 0.6661) with the same MRR and Top-1. Only `Q06` (invoice) and `Q08` (minutes) change per query: Dense loses `Q08` at Top-1 and Hybrid RRF loses `Q06` at Top-1, which the reranker recovers for `Q06`.

### Latency Percentiles & Combined GPU Footprint

- **Latency (p50 / p95)**: BM25 (`0.3 ms` / `0.6 ms`), Dense (`34.9 ms` / `50.1 ms`), Hybrid RRF (`41.4 ms` / `53.2 ms`), Hybrid + Reranker (`241.3 ms` / `271.1 ms`).
- **Measured Retrieval Gain**: Adding Cross-Encoder reranking on top of Hybrid RRF improves **Top-1 accuracy from 68.75% to 93.75%** and **MRR@5 from 0.7500 to 0.8750**, resolving exact-identifier and financial-figure ambiguities across documents.
- **Combined RTX 3050 6GB VRAM Footprint** (`BAAI/bge-m3` FP16 + `BAAI/bge-reranker-v2-m3` FP16 co-resident): `2,174.2 MB` active allocated (`2,219.1 MB` peak allocated), `3,168.0 MB` reserved (`4,152.0 MB` peak reserved) out of `6,143.5 MB` total VRAM, serialized via `_GPU_INFERENCE_LOCK`.
- **Remaining OCR-Induced Failure (`Q08`)**: all four methods miss `pdf_scan_02_bien_ban_nghiem_thu.pdf` at Top-1 for `Q08`, because scanned-page OCR drops Vietnamese diacritics in key query terms (e.g., `"Tiêu chun k thut"` instead of `"tiêu chuẩn kỹ thuật"`).

> [!NOTE] 📌
> Benchmark Environment Disclosure: the M04 four-way evaluation was re-run on 2026-12-03 and 2026-12-06 against the Docker Qdrant container (`docker_localhost_6333`, collection `vietnamese_documents_m04_eval`), so latencies include local network transport. The earlier run used `embedded_in_memory` Qdrant. Ground truth is now defined by text anchors inside each expected document instead of chunk indices (verified to select the same 58 relevant chunks), so chunking changes no longer silently invalidate it; the benchmark also builds its BM25 index in a temporary file instead of overwriting the application's `data/bm25_index.json`.

*References:* `data/hybrid_retrieval_report.md`, `data/hybrid_retrieval_report.json`
