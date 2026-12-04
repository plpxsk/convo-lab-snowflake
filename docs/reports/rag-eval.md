# RAG evaluation: current results

- Run: `rag-structure-k8-v2-20261120`, generated on 2026-11-20.
- Refreshed from stored Snowflake results using the current reporting code.
- No new answers or judgments were generated for this refresh.

## Current pipeline

- Questions: 200 held-out `EVAL_200` questions, excluded from search by conversation ID.
- Corpus: 81,179 answer segments with complete questions and answer segments up to 1,200 characters.
- Splitter preserves paragraphs and fenced code where possible; oversized blocks use line/word boundaries.
- Retrieval: `[retrieval].k = 8`, shared by search, ask, eval, and agent; no task-type filter in this eval.
- Generator: `mistral-7b`, temperature 0, 600 output tokens.
- Judge: `llama3.3-70b`, temperature 0; receives full retrieved context.
- Current reporting excludes scores outside 1–5 from means.
- Win/tie/loss uses only pairs with valid correctness scores on both sides.
- `n` counts matched answers; `scored_pairs` and `missing_pairs` describe correctness coverage.
- Means use available valid scores independently; their denominators can differ.

## Results

| task_type | n | scored_pairs | missing_pairs | no_rag_correct | rag_correct | no_rag_help | rag_help | rag_ctx | win | tie | loss |
|---|---|---|---|---|---|---|---|---|---|---|---|
| code | 29 | 28 | 1 | 3.11 | 4.00 | 3.68 | 4.21 | 4.16 | 0.46 | 0.46 | 0.07 |
| creative | 29 | 29 | 0 | 3.79 | 3.90 | 4.21 | 4.24 | 4.68 | 0.21 | 0.66 | 0.14 |
| math | 29 | 29 | 0 | 3.21 | 3.34 | 3.48 | 3.59 | 3.88 | 0.24 | 0.59 | 0.17 |
| other | 29 | 29 | 0 | 3.14 | 3.66 | 3.24 | 3.79 | 4.89 | 0.38 | 0.52 | 0.10 |
| planning | 28 | 28 | 0 | 4.00 | 3.93 | 4.50 | 4.21 | 3.64 | 0.32 | 0.32 | 0.36 |
| roleplay | 28 | 28 | 0 | 3.50 | 3.39 | 4.50 | 3.86 | 4.07 | 0.14 | 0.54 | 0.32 |
| trivia | 28 | 28 | 0 | 4.46 | 4.54 | 4.39 | 4.36 | 4.63 | 0.11 | 0.71 | 0.18 |
| ALL | 200 | 199 | 1 | 3.60 | 3.82 | 3.99 | 4.04 | 4.29 | 0.27 | 0.54 | 0.19 |

## Findings and limits

- Correctness: no-RAG 3.60, RAG 3.82; helpfulness: 3.99 versus 4.04.
- Code gains most in this run: 3.11 to 4.00.
- Planning and roleplay score lower with retrieval.
- 199 of 200 correctness pairs are scored; one no-RAG judgment remains missing after retry.
- Context relevance is 4.29 after excluding invalid legacy scores; it is not directly comparable to old unfiltered report means.
- Current judge code rejects out-of-range verdicts and makes invalid stored judgments eligible for retry.
- This refresh does not rejudge historical answers or rewrite stored scores.
- One judge and 28–29 questions per type limit confidence; there is no full human audit.
- Reference matching can penalize valid alternative answers.
- Segmentation did not beat the previous truncated k=8 pipeline in the recorded experiment; the active implementation still uses segments.

## Refresh

```sh
make report-eval
.venv/bin/convo eval report --run-id rag-structure-k8-v2-20261120 --markdown
```

- `make report-eval` prints the latest run with current reporting logic; it does not modify this file.
- Use an explicit run ID to reproduce this table; update this page and the README after a new run.
- `make eval` generates and judges a new run; it incurs model calls.

## Previous experiments

- [Original baseline, 2026-11-13](rag-baseline.md): four truncated Q/A examples.
- [Retrieval count, k = 2, 4, 8](rag-k.md): evidence for choosing k=8.
- [Structure-aware segments versus truncation](rag-structure.md): segmentation experiment and paired comparison.
- Historical tables retain their original scoring rules; reprinting them with current code can yield different means or rates.
