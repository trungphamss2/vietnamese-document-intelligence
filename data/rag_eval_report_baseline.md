# Agentic RAG Evaluation Report (baseline)

- **Date**: 2026-12-04 20:26:11  |  **Commit**: `f561aa6`  |  **Dataset**: v1.0-draft (21 questions)
- **LLM**: `nvidia/nemotron-3.5-super-vl:free`  |  **top_k**: 5  |  **reranking**: True  |  **RAGAS**: off

## Behaviour

- False refusal rate (answerable questions refused): **0.0%**
- Unsupported answer rate (unanswerable questions answered): **n/a**
- Errors: **0**

## Metrics by group

| Group | N | Correct behaviour | Fact recall | Evidence retrieved | Evidence cited | Citation precision | Faithfulness | Context recall | Factual correctness | Avg latency | Avg tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 21 | 100.0% | 100.0% | 100.0% | 100.0% | 90.5% | n/a | n/a | n/a | 10,063 ms | 2,951 |
| type: simple | 21 | 100.0% | 100.0% | 100.0% | 100.0% | 90.5% | n/a | n/a | n/a | 10,063 ms | 2,951 |
| source: native | 21 | 100.0% | 100.0% | 100.0% | 100.0% | 90.5% | n/a | n/a | n/a | 10,063 ms | 2,951 |

## Per question

| ID | Type | Source | Correct | Facts | Retrieved | Cited | Latency | Tokens | Error |
| --- | --- | --- | :---: | ---: | ---: | ---: | ---: | ---: | --- |
| S01 | simple | native | yes | 100.0% | 100.0% | 100.0% | 7,670 ms | 2,363 |  |
| S02 | simple | native | yes | 100.0% | 100.0% | 100.0% | 7,760 ms | 2,734 |  |
| S03 | simple | native | yes | 100.0% | 100.0% | 100.0% | 13,503 ms | 3,659 |  |
| S04 | simple | native | yes | 100.0% | 100.0% | 100.0% | 6,367 ms | 2,538 |  |
| S05 | simple | native | yes | 100.0% | 100.0% | 100.0% | 6,850 ms | 2,683 |  |
| S06 | simple | native | yes | 100.0% | 100.0% | 100.0% | 5,453 ms | 1,980 |  |
| S07 | simple | native | yes | 100.0% | 100.0% | 100.0% | 7,194 ms | 2,133 |  |
| S08 | simple | native | yes | 100.0% | 100.0% | 100.0% | 6,353 ms | 2,722 |  |
| S09 | simple | native | yes | 100.0% | 100.0% | 100.0% | 13,122 ms | 2,826 |  |
| S10 | simple | native | yes | 100.0% | 100.0% | 100.0% | 8,186 ms | 2,750 |  |
| S11 | simple | native | yes | 100.0% | 100.0% | 100.0% | 12,059 ms | 2,758 |  |
| S12 | simple | native | yes | 100.0% | 100.0% | 100.0% | 12,346 ms | 2,965 |  |
| S13 | simple | native | yes | 100.0% | 100.0% | 100.0% | 10,201 ms | 3,266 |  |
| S14 | simple | native | yes | 100.0% | 100.0% | 100.0% | 7,106 ms | 2,839 |  |
| S15 | simple | native | yes | 100.0% | 100.0% | 100.0% | 30,517 ms | 5,665 |  |
| S16 | simple | native | yes | 100.0% | 100.0% | 100.0% | 15,803 ms | 4,121 |  |
| S17 | simple | native | yes | 100.0% | 100.0% | 100.0% | 7,749 ms | 2,872 |  |
| S18 | simple | native | yes | 100.0% | 100.0% | 100.0% | 6,743 ms | 2,704 |  |
| S19 | simple | native | yes | 100.0% | 100.0% | 100.0% | 8,495 ms | 2,684 |  |
| S20 | simple | native | yes | 100.0% | 100.0% | 100.0% | 11,118 ms | 3,058 |  |
| S21 | simple | native | yes | 100.0% | 100.0% | 100.0% | 6,733 ms | 2,643 |  |

Metric definitions: see `app/evaluation/rag_eval.py` (deterministic) and `app/evaluation/ragas_metrics.py` (LLM-judged).
