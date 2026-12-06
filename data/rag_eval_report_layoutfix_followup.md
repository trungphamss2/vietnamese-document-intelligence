# Agentic RAG Evaluation Report (layoutfix_followup)

- **Date**: 2026-12-06 21:04:55  |  **Commit**: `6f4c8da`  |  **Dataset**: v1.0-draft (1 questions)
- **LLM**: `nvidia/nemotron-3.5-super-vl:free`  |  **top_k**: 5  |  **reranking**: True  |  **compression**: False  |  **numeric guardrail**: False  |  **self-contained follow-up**: True  |  **RAGAS**: off

## Behaviour

- False refusal rate (answerable questions refused): **0.0%**
- Unsupported answer rate (unanswerable questions answered): **n/a**
- Errors: **0**
- Answers flagged by the numeric guardrail: **0**

## Metrics by group

| Group | N | Correct behaviour | Fact recall | Evidence retrieved | Evidence cited | Citation precision | Faithfulness | Context recall | Factual correctness | Avg latency | Avg tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | n/a | n/a | n/a | 25,344 ms | 8,229 |
| type: multi_hop | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | n/a | n/a | n/a | 25,344 ms | 8,229 |
| source: mixed | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | n/a | n/a | n/a | 25,344 ms | 8,229 |

## Per question

| ID | Type | Source | Correct | Facts | Retrieved | Cited | Latency | Tokens | Error |
| --- | --- | --- | :---: | ---: | ---: | ---: | ---: | ---: | --- |
| M09 | multi_hop | mixed | yes | 100.0% | 100.0% | 100.0% | 25,344 ms | 8,229 |  |

Metric definitions: see `app/evaluation/rag_eval.py` (deterministic) and `app/evaluation/ragas_metrics.py` (LLM-judged).
