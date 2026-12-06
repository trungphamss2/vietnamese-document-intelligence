# Agentic RAG Evaluation (Milestone 06)

## Agentic RAG End-to-End Evaluation (Milestone 06 baseline)

`data/ground_truth/rag_eval_dataset.json` holds 47 Vietnamese questions over the 10 demo documents, each with a reference answer, the facts a correct answer must contain, and its evidence located by **text anchors** (not chunk indices, so chunker changes do not invalidate it):

| Group | Questions | Purpose |
| --- | ---: | --- |
| `simple` / native documents | 25 | Single-fact lookups in PDF text, DOCX and XLSX |
| `simple` / scanned documents | 6 | Lookups that depend on OCR output |
| `multi_hop` | 9 | Cross-document reasoning (2 of them mix scanned and native sources) |
| `unanswerable` | 7 | The answer is absent; the correct behaviour is `insufficient_evidence` |

The set is a draft written from the demo documents and should be reviewed before results are reported as authoritative.

`scripts/evaluate_rag.py` runs every question through the full LangGraph pipeline and reports:

- **Deterministic metrics** (no judge LLM): correct behaviour (answer vs. refuse), false refusal rate, unsupported answer rate, fact recall, evidence retrieved, evidence cited, citation precision, latency, LLM calls and tokens, all broken down by question and source type.
- **RAGAS metrics** with `--ragas` (judge LLM, `pip install -r requirements-eval.txt`): faithfulness, context recall, factual correctness. RAGAS telemetry is disabled by the script.

```powershell
python scripts/index_demo_dataset.py               # index the demo documents into Qdrant + BM25
python scripts/evaluate_rag.py --ids S01,M01,U01   # smoke test (a few LLM calls)
python scripts/evaluate_rag.py --ragas             # full baseline -> data/rag_eval_report_baseline.{json,md}
python scripts/evaluate_rag.py --resume            # continue after a daily quota stopped the run
```

The script waits `--delay` seconds (default 3) between questions, prints the remaining OpenRouter free quota before starting, stops cleanly when the provider quota is exhausted (saving the finished questions), and `--resume` re-runs only the missing or failed questions with the same model.

**Baseline (complete, 2026-12-06)**: all **47 questions**, run on 2026-12-04, 2026-12-05 and 2026-12-06 (the free quota of 50 requests stopped the first two days; `--resume` continued) with `nvidia/nemotron-3.5-super-vl:free` on OpenRouter, without RAGAS, all Milestone 06 options off. Report: `data/rag_eval_report_baseline.{json,md}`.

| Group | N | Correct behaviour | Fact recall | Evidence retrieved | Citation precision | Avg latency | Avg tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 47 | 97.9% | 96.7% | 97.9% | 93.3% | 13.2 s | 3,903 |
| `simple` (native + scanned) | 31 | 100.0% | 100.0% | 100.0% | 93.5% | 9.7 s | 2,937 |
| `multi_hop` | 9 | 88.9% | 85.2% | 90.7% | 92.6% | 20.8 s | 5,879 |
| `unanswerable` | 7 | 100.0% | n/a | n/a | n/a | 19.0 s | 5,643 |

False refusal rate (answerable questions refused): 2.5% (1 of 40, `M09`).

No unanswerable question was answered (unsupported answer rate 0%) and no run errors occurred. The two multi-hop misses are both **retrieval** failures, checked offline with the hybrid search alone:

- `M09` (scanned minutes + staff XLSX, refused): the second hop needs the name found by the first hop. The follow-up query the LLM proposed (`mã nhân viên của cán bộ phụ trách Bên A trong danh sách nhân sự`) does not contain the name, and the staff row is not in its top 5; the same query with the name (`mã nhân viên của Nguyễn Văn Nam ...`) returns that row at rank 1. The answer correctly named the representative and said the code was not found, rather than guessing.
- `M07` (2 of 3 facts): the sentence `Do đó, việc xây dựng pipeline xử lý On-Premise hoặc Cloud nội địa là bắt buộc.` is a 78-character chunk of its own, separated from the Decree 13/2023 sentence it concludes, and no tested query ranks it in the top 5.

The set is still an unreviewed draft. Each question costs at least 2 LLM calls (more for multi-hop), and `--ragas` adds several judge calls per answered question.

## Contextual Compression (Milestone 06)

With `RAG_ENABLE_CONTEXT_COMPRESSION=True`, each evidence chunk is split into units (sentences for prose, rows for tables) and the existing `bge-reranker-v2-m3` scores every unit against the question and the sub-queries that retrieved the chunk. Units scoring at least `RAG_COMPRESSION_THRESHOLD`, plus the `RAG_COMPRESSION_MIN_KEEP_UNITS` best units, are sent to the LLM; table titles and header rows are always kept, and removed sentences are marked with `…`. Only the generation prompt is compressed: citations, excerpts and the evidence returned for evaluation keep the original chunk text. If scoring fails, the chunk is sent uncompressed. It is **off by default** so the Milestone 05 baseline stays comparable.

Single line breaks are not treated as sentence boundaries, because PDF text breaks lines inside sentences and between a table label and its values (e.g. `7. Lợi nhuận sau thuế (NPAT)` / `5.680` / `10.664`); such chunks are therefore compressed little or not at all.

Offline calibration (2026-12-04, no LLM): top-5 hybrid results for the 40 answerable questions of the evaluation set, scored against the question only, checking whether each evidence anchor survives compression:

| Threshold | Min. kept units | Evidence anchors kept | Evidence text sent |
| ---: | ---: | ---: | ---: |
| 0.01 | 1 | 44 / 44 | 71.3% |
| **0.02** | **2** | **44 / 44** | **87.3%** |
| 0.02 | 1 | 42 / 44 (M07, M08 lost) | 70.3% |
| 0.10 | 2 | 44 / 44 | 86.8% |

The default (0.02 / 2) keeps every evidence anchor and removes about 13% of the evidence text. Keeping only one unit per chunk saves about 30%, and at threshold 0.01 it still kept every anchor here, but the margin is thin: at 0.02 it already dropped the evidence of two multi-hop questions, so the default stays conservative. The effect on answer quality and tokens has **not been measured with an LLM yet**: run `python scripts/evaluate_rag.py --tag compression` with compression enabled and compare it with the baseline report (`--resume` refuses to mix runs with different compression settings).

## Numeric Grounding Guardrail (Milestone 06)

With `RAG_ENABLE_NUMERIC_GUARDRAIL=True`, every number in a generated answer (amounts, percentages, dates, counts, codes) must appear in the chunks the answer cites, or in the question. The check is deterministic and makes no extra LLM call. If a number is missing, the answer is regenerated once with feedback naming the number; if it is still missing, the answer is returned with `unsupported_numbers` set and `validation_passed=false` rather than being hidden or turned into a refusal, because the check itself can be wrong.

A number matches when one of its readings matches the evidence: Vietnamese and English separators (`1.200.000.000` and `1,2 tỷ`), unit words (`58.200 triệu` against a table in millions), and dates written differently (`28/04/2026`, `28 tháng 4 năm 2026`). Sums and differences of two evidence numbers are accepted for comparison answers (`cao hơn 50.000.000`, `tăng 15.7 điểm`), but only between decimals or numbers of at least 1000; small integers must appear literally.

Offline check (2026-12-04, no LLM, `data/rag_eval_report_baseline.json`):

| Check | Result |
| --- | --- |
| Correct baseline answers (S01–S21) flagged | 0 / 21 |
| Reference answers of all 40 answerable questions flagged | 1 / 40 (S13 mentions "quý 2" from a chunk the reference does not cite) |
| Baseline answers with one number deliberately changed, caught | 20 / 21 |

**Limitation**: matching is by value, not by position, so a wrong small number is missed when the same value appears elsewhere in the cited chunks (the missed case changed `02 ngày` to `03 ngày` in a chunk that also contains a 3). Numbers written only in words are not checked. Like compression, the guardrail is off by default and its effect on real LLM answers has not been measured yet.

## Fixes for the Baseline Multi-Hop Misses (Milestone 06)

Two settings address the two retrieval failures found by the baseline (`M09`, `M07`, see the baseline above). Both are **off by default** so the baseline stays reproducible. Only the first has been run with an LLM so far (below).

- **`RAG_SELF_CONTAINED_FOLLOWUP=True`** adds one rule to the answer prompt: a follow-up `missing_query` must name the people, codes and documents already found in the evidence instead of referring to them indirectly. The follow-up hop searches with that query alone, so `mã nhân viên của người đại diện Bên A` cannot find the staff row, while `mã nhân viên của Nguyễn Văn Nam` returns it at rank 1 (checked offline on 2026-12-05). The change is prompt-only; whether the LLM follows it is to be measured with `--tag` runs.
- **`CHUNK_MERGE_TAIL_BELOW`** (characters, `0` = off) appends the last fragment of a text segment to the previous chunk when it is shorter than the threshold, so a closing sentence such as `Do đó, việc xây dựng pipeline xử lý On-Premise ... là bắt buộc.` stays with the sentence it concludes. It changes chunking, so it only takes effect after re-indexing (`scripts/index_demo_dataset.py`).

Offline check of `CHUNK_MERGE_TAIL_BELOW` (2026-12-06, no LLM, throw-away Qdrant collection and BM25 file; each answerable question searched once with its full text, top 5):

| `CHUNK_MERGE_TAIL_BELOW` | Chunks | RAG evidence anchors in top 5 | M04 Recall@5 | M04 top-1 chunk relevant | M04 top-1 document correct |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 (off) | 101 | 44 / 50 | 58.85% | 13 / 16 | 15 / 16 |
| 100 | 98 | **45 / 50** (`M07` recovered) | 58.85% | 12 / 16 | 15 / 16 |
| 150 | 98 | 45 / 50 | 58.85% | 12 / 16 | not measured |
| 200 | 95 | 45 / 50 | 58.85% | 12 / 16 | not measured |

The one M04 change is `Q15`: the 92-character payment sentence of the cloud price list joins the API quota chunk, and another chunk of the same document moves to rank 1; all three relevant chunks stay in the top 5. The remaining misses in this check (`M02`, `M03`, `M05`, `M06`, `M09`) are multi-hop questions searched with the whole question, which the pipeline does not do (it decomposes them; the baseline answered all but `M09` correctly).

**LLM run of `RAG_SELF_CONTAINED_FOLLOWUP=True`** (2026-12-06, the 9 `multi_hop` questions only, same model and index as the baseline, `LLM_MAX_TOKENS=8192`; report `data/rag_eval_report_followup.{json,md}`):

| | Baseline (`multi_hop`) | Self-contained follow-up |
| --- | ---: | ---: |
| Correct behaviour (answer vs. refuse) | 8 / 9 | 9 / 9 |
| Fact recall | 85.2% | 85.2% |
| Evidence retrieved | 90.7% | 96.3% |
| Evidence cited | 90.7% | 85.2% |
| Citation precision | 92.6% | 85.2% |

- `M01`–`M08`: same facts, evidence and LLM call counts as the baseline, so the extra rule changed nothing where no follow-up was needed. `M07` still misses its third fact, which needs the chunking fix and a re-index.
- `M09`: the follow-up query now names the person (`mã nhân viên của Ông Nguyễn Văn Nam trong danh sách nhân sự ...`) and the staff row with `NV0101` is retrieved, so the **retrieval** failure is fixed. The **answer is wrong**, however (`Đỗ Minh Tuấn, mã nhân viên NV0315`): the OCR of the scanned minutes puts the lines of the two parties in the wrong order (`Ông Nguyễn Văn Nam` appears under `BÊN B`, and `BÊN A` is followed by its staff member `Ông Đỗ Minh Tuấn`), and the model followed that text. The baseline answer named the right person and admitted the code was missing; this one is confidently wrong, which "correct behaviour" (answered vs. refused) does not capture. The remaining cause is the known OCR reading-order weakness ([BENCHMARKS.md](BENCHMARKS.md), OCR section), not retrieval.
- With the default `LLM_MAX_TOKENS=4096`, `M09` failed twice with `finish_reason=length` (the reasoning model used the whole budget before answering; the baseline `M09` already used 5,992 completion tokens over 3 calls). The limit only matters when it is reached, and no baseline question reached it.

The setting stays **off by default**: it fixes the retrieval step but does not yet improve any answer on this set.

**After the OCR reading-order fix** ([BENCHMARKS.md](BENCHMARKS.md), OCR section) and a re-index (2026-12-06), replaying the baseline's own sub-queries against the new index without the LLM gives the same evidence retrieval for all 40 answerable questions. `M09` was then run once more with the LLM in each configuration (`LLM_MAX_TOKENS=8192`; reports `data/rag_eval_report_layoutfix.{json,md}` and `data/rag_eval_report_layoutfix_followup.{json,md}`):

| `M09` on the re-indexed data | Answer | Fact recall | Evidence retrieved / cited |
| --- | --- | ---: | ---: |
| Self-contained follow-up off | `Ông Nguyễn Văn Nam ... mã nhân viên của ông là NV0101` | 100% | 100% / 100% |
| Self-contained follow-up on | `Ông Nguyễn Văn Nam ... mã nhân viên ... là NV0101` | 100% | 100% / 100% |

With the party lines in the right order, the model named the representative in its follow-up query even without the new rule (`danh sách nhân sự và mã nhân viên của Nguyễn Văn Nam`), so the reading-order fix alone resolved `M09` here. These are single runs of one question; the full 47-question set has not been re-run on the new index.
