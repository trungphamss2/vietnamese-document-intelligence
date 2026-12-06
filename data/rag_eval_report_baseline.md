# Agentic RAG Evaluation Report (baseline)

- **Date**: 2026-12-06 18:36:23  |  **Commit**: `6f4c8da`  |  **Dataset**: v1.0-draft (47 questions)
- **LLM**: `nvidia/nemotron-3.5-super-vl:free`  |  **top_k**: 5  |  **reranking**: True  |  **compression**: False  |  **numeric guardrail**: False  |  **self-contained follow-up**: False  |  **RAGAS**: off

## Behaviour

- False refusal rate (answerable questions refused): **2.5%**
- Unsupported answer rate (unanswerable questions answered): **0.0%**
- Errors: **0**
- Answers flagged by the numeric guardrail: **0**

## Metrics by group

| Group | N | Correct behaviour | Fact recall | Evidence retrieved | Evidence cited | Citation precision | Faithfulness | Context recall | Factual correctness | Avg latency | Avg tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 47 | 97.9% | 96.7% | 97.9% | 97.9% | 93.3% | n/a | n/a | n/a | 13,209 ms | 3,903 |
| type: multi_hop | 9 | 88.9% | 85.2% | 90.7% | 90.7% | 92.6% | n/a | n/a | n/a | 20,808 ms | 5,879 |
| type: simple | 31 | 100.0% | 100.0% | 100.0% | 100.0% | 93.5% | n/a | n/a | n/a | 9,694 ms | 2,937 |
| type: unanswerable | 7 | 100.0% | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 19,007 ms | 5,643 |
| source: mixed | 2 | 50.0% | 50.0% | 75.0% | 75.0% | 66.7% | n/a | n/a | n/a | 31,124 ms | 7,434 |
| source: native | 38 | 100.0% | 99.0% | 99.0% | 99.0% | 93.8% | n/a | n/a | n/a | 12,644 ms | 3,814 |
| source: scanned | 7 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | n/a | n/a | n/a | 11,156 ms | 3,380 |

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
| S22 | simple | native | yes | 100.0% | 100.0% | 100.0% | 8,231 ms | 2,273 |  |
| S23 | simple | native | yes | 100.0% | 100.0% | 100.0% | 7,798 ms | 2,989 |  |
| S24 | simple | native | yes | 100.0% | 100.0% | 100.0% | 6,171 ms | 2,619 |  |
| S25 | simple | native | yes | 100.0% | 100.0% | 100.0% | 17,279 ms | 4,015 |  |
| SC01 | simple | scanned | yes | 100.0% | 100.0% | 100.0% | 7,051 ms | 2,510 |  |
| SC02 | simple | scanned | yes | 100.0% | 100.0% | 100.0% | 7,995 ms | 2,730 |  |
| SC03 | simple | scanned | yes | 100.0% | 100.0% | 100.0% | 7,984 ms | 3,055 |  |
| SC04 | simple | scanned | yes | 100.0% | 100.0% | 100.0% | 11,312 ms | 3,469 |  |
| SC05 | simple | scanned | yes | 100.0% | 100.0% | 100.0% | 7,102 ms | 2,723 |  |
| SC06 | simple | scanned | yes | 100.0% | 100.0% | 100.0% | 8,253 ms | 2,686 |  |
| M01 | multi_hop | native | yes | 100.0% | 100.0% | 100.0% | 12,427 ms | 4,879 |  |
| M02 | multi_hop | native | yes | 100.0% | 100.0% | 100.0% | 13,776 ms | 4,628 |  |
| M03 | multi_hop | native | yes | 100.0% | 100.0% | 100.0% | 29,947 ms | 9,189 |  |
| M04 | multi_hop | native | yes | 100.0% | 100.0% | 100.0% | 9,052 ms | 3,080 |  |
| M05 | multi_hop | native | yes | 100.0% | 100.0% | 100.0% | 21,497 ms | 7,383 |  |
| M06 | multi_hop | native | yes | 100.0% | 100.0% | 100.0% | 23,176 ms | 4,394 |  |
| M07 | multi_hop | native | yes | 66.7% | 66.7% | 66.7% | 15,151 ms | 4,494 |  |
| M08 | multi_hop | mixed | yes | 100.0% | 100.0% | 100.0% | 13,280 ms | 4,684 |  |
| M09 | multi_hop | mixed | no | 0.0% | 50.0% | 50.0% | 48,967 ms | 10,183 |  |
| U01 | unanswerable | native | yes | n/a | n/a | n/a | 14,416 ms | 5,744 |  |
| U02 | unanswerable | native | yes | n/a | n/a | n/a | 23,581 ms | 6,786 |  |
| U03 | unanswerable | native | yes | n/a | n/a | n/a | 24,832 ms | 6,869 |  |
| U04 | unanswerable | native | yes | n/a | n/a | n/a | 8,408 ms | 2,809 |  |
| U05 | unanswerable | native | yes | n/a | n/a | n/a | 12,559 ms | 5,391 |  |
| U06 | unanswerable | scanned | yes | n/a | n/a | n/a | 28,392 ms | 6,490 |  |
| U07 | unanswerable | native | yes | n/a | n/a | n/a | 20,859 ms | 5,409 |  |

Metric definitions: see `app/evaluation/rag_eval.py` (deterministic) and `app/evaluation/ragas_metrics.py` (LLM-judged).
