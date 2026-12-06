# Agentic RAG Evaluation Report (followup)

- **Date**: 2026-12-06 18:48:28  |  **Commit**: `6f4c8da`  |  **Dataset**: v1.0-draft (9 questions)
- **LLM**: `nvidia/nemotron-3.5-super-vl:free`  |  **top_k**: 5  |  **reranking**: True  |  **compression**: False  |  **numeric guardrail**: False  |  **self-contained follow-up**: True  |  **RAGAS**: off

## Behaviour

- False refusal rate (answerable questions refused): **0.0%**
- Unsupported answer rate (unanswerable questions answered): **n/a**
- Errors: **0**
- Answers flagged by the numeric guardrail: **0**

## Metrics by group

| Group | N | Correct behaviour | Fact recall | Evidence retrieved | Evidence cited | Citation precision | Faithfulness | Context recall | Factual correctness | Avg latency | Avg tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 9 | 100.0% | 85.2% | 96.3% | 85.2% | 85.2% | n/a | n/a | n/a | 22,534 ms | 6,057 |
| type: multi_hop | 9 | 100.0% | 85.2% | 96.3% | 85.2% | 85.2% | n/a | n/a | n/a | 22,534 ms | 6,057 |
| source: mixed | 2 | 100.0% | 50.0% | 100.0% | 50.0% | 50.0% | n/a | n/a | n/a | 43,188 ms | 8,626 |
| source: native | 7 | 100.0% | 95.2% | 95.2% | 95.2% | 95.2% | n/a | n/a | n/a | 16,633 ms | 5,323 |

## Per question

| ID | Type | Source | Correct | Facts | Retrieved | Cited | Latency | Tokens | Error |
| --- | --- | --- | :---: | ---: | ---: | ---: | ---: | ---: | --- |
| M01 | multi_hop | native | yes | 100.0% | 100.0% | 100.0% | 15,335 ms | 4,055 |  |
| M02 | multi_hop | native | yes | 100.0% | 100.0% | 100.0% | 11,654 ms | 4,429 |  |
| M03 | multi_hop | native | yes | 100.0% | 100.0% | 100.0% | 32,377 ms | 9,799 |  |
| M04 | multi_hop | native | yes | 100.0% | 100.0% | 100.0% | 10,040 ms | 3,042 |  |
| M05 | multi_hop | native | yes | 100.0% | 100.0% | 100.0% | 17,415 ms | 6,991 |  |
| M06 | multi_hop | native | yes | 100.0% | 100.0% | 100.0% | 13,027 ms | 4,467 |  |
| M07 | multi_hop | native | yes | 66.7% | 66.7% | 66.7% | 16,584 ms | 4,477 |  |
| M08 | multi_hop | mixed | yes | 100.0% | 100.0% | 100.0% | 12,923 ms | 4,739 |  |
| M09 | multi_hop | mixed | yes | 0.0% | 100.0% | 0.0% | 73,453 ms | 12,514 |  |

Metric definitions: see `app/evaluation/rag_eval.py` (deterministic) and `app/evaluation/ragas_metrics.py` (LLM-judged).
