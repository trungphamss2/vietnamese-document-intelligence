# MILESTONE 04 – HYBRID RETRIEVAL & RERANKING BENCHMARK REPORT

**Date:** 2026-12-06 21:02:06  
**Dataset:** 10 Synthetic Vietnamese Documents (101 Chunks)  
**Queries:** 16 Vietnamese Queries (K=5, Candidate Limit=20, RRF k=60)  
**Qdrant Mode:** `docker_localhost_6333`  
**Models:** `BAAI/bge-m3` (FP16) + BM25 (`PositiveBM25Okapi`) + `BAAI/bge-reranker-v2-m3` (FP16)

---

## 1. Four-Way Retrieval Comparison (K=5)

| Configuration | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Top-1 Doc Acc | Top-3 Doc Acc | Avg Latency | p50 Latency | p95 Latency |
|---|---|---|---|---|---|---|---|---|---|
| **BM25 Only (Sparse)** | 50.52% | 32.5% | 0.6844 | 0.5258 | 68.75% | 75.0% | 0.4 ms | 0.3 ms | 0.6 ms |
| **Dense Only (BGE-M3)** | 58.59% | 41.25% | 0.6979 | 0.5896 | 62.5% | 87.5% | 37.1 ms | 34.9 ms | 50.1 ms |
| **Hybrid Search (RRF)** | 56.77% | 37.5% | 0.7500 | 0.5857 | 68.75% | 81.25% | 39.9 ms | 41.4 ms | 53.2 ms |
| **Hybrid + Cross-Encoder Reranker** | 60.94% | 42.5% | 0.8750 | 0.6661 | 93.75% | 93.75% | 244.9 ms | 241.3 ms | 271.1 ms |

---

## 2. Combined Hardware VRAM Footprint (BGE-M3 + BGE-Reranker FP16)

- **GPU Device:** NVIDIA GeForce RTX 3050 6GB Laptop GPU (6143.5 MB Total)
- **Active Tensor VRAM (Allocated):** 2174.2 MB (Peak: 2219.1 MB)
- **PyTorch Caching Pool (Reserved):** 3168.0 MB (Peak: 4152.0 MB)

---

## 3. Per-Query Breakdown (MRR@5, nDCG@5, Top-1 Doc Match)

| ID | Expected Doc | BM25 Top-1 | Dense Top-1 | Hybrid RRF Top-1 | Hybrid+Rerank Top-1 | Rerank MRR@5 | Rerank Latency |
|---|---|---|---|---|---|---|---|
| Q01 | `hop_dong_dich_vu_cntt` | ✅ (1.00) | ✅ (1.00) | ❌ (0.50) | ✅ (0.50) | 0.5000 | 269.9 ms |
| Q02 | `hop_dong_dich_vu_cntt` | ✅ (1.00) | ✅ (1.00) | ✅ (1.00) | ✅ (1.00) | 1.0000 | 274.8 ms |
| Q03 | `bao_cao_tai_chinh` | ✅ (1.00) | ✅ (1.00) | ✅ (1.00) | ✅ (1.00) | 1.0000 | 232.3 ms |
| Q04 | `bao_cao_tai_chinh` | ✅ (1.00) | ❌ (0.50) | ✅ (1.00) | ✅ (1.00) | 1.0000 | 233.9 ms |
| Q05 | `hoa_don_vat` | ✅ (1.00) | ✅ (1.00) | ✅ (1.00) | ✅ (1.00) | 1.0000 | 245.2 ms |
| Q06 | `hoa_don_vat` | ❌ (0.20) | ✅ (1.00) | ❌ (0.25) | ✅ (1.00) | 1.0000 | 260.0 ms |
| Q07 | `bien_ban_nghiem_thu` | ❌ (0.25) | ❌ (0.00) | ❌ (0.50) | ✅ (1.00) | 1.0000 | 241.7 ms |
| Q08 | `bien_ban_nghiem_thu` | ❌ (0.00) | ❌ (0.00) | ❌ (0.00) | ❌ (0.00) | 0.0000 | 226.5 ms |
| Q09 | `quy_che_noi_bo` | ✅ (1.00) | ✅ (1.00) | ✅ (1.00) | ✅ (1.00) | 1.0000 | 227.6 ms |
| Q10 | `quy_che_noi_bo` | ✅ (0.50) | ✅ (0.50) | ✅ (0.50) | ✅ (0.50) | 0.5000 | 246.8 ms |
| Q11 | `de_xuat_du_an_rag` | ✅ (1.00) | ✅ (1.00) | ✅ (1.00) | ✅ (1.00) | 1.0000 | 235.9 ms |
| Q12 | `de_xuat_du_an_rag` | ✅ (0.50) | ❌ (0.50) | ✅ (1.00) | ✅ (1.00) | 1.0000 | 240.9 ms |
| Q13 | `ke_hoach_ngan_sach` | ❌ (0.00) | ❌ (0.33) | ❌ (0.25) | ✅ (1.00) | 1.0000 | 234.8 ms |
| Q14 | `quan_ly_nhan_su` | ❌ (0.50) | ✅ (1.00) | ✅ (1.00) | ✅ (1.00) | 1.0000 | 251.9 ms |
| Q15 | `bang_gia_dich_vu_cloud` | ✅ (1.00) | ✅ (1.00) | ✅ (1.00) | ✅ (1.00) | 1.0000 | 267.0 ms |
| Q16 | `ban_tin_cong_nghe` | ✅ (1.00) | ❌ (0.33) | ✅ (1.00) | ✅ (1.00) | 1.0000 | 228.6 ms |
