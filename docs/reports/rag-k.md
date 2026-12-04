# RAG retrieval count: k = 2, 4, 8

- Historical results below retain the original scoring; current CLI reports exclude out-of-range scores and use only scored pairs for win/tie/loss.

- Follow-up: [structure-aware segments versus truncation](rag-structure.md).

- Run on 2026-11-20 over the same `EVAL_200` questions.
- Run IDs: `rag-k2-20261120`, `rag-k4-20261120`, `rag-k8-20261120`.
- Generator: `mistral-7b`, temperature 0, 600 output tokens.
- Judge: `llama3.3-70b`, temperature 0.
- Each run generated fresh no-RAG and RAG answers.
- Retrieval used no task-type filter.
- Each chunk contains up to 600 question characters and 1,200 answer characters.
- The judge received the full retrieved context; its previous 8,000-character truncation was removed.
- No retrieval defaults were changed.

## Overall results

| k | No-RAG correctness | RAG correctness | RAG helpfulness | RAG context relevance | Mean context characters |
|---|---|---|---|---|---|
| 2 | 3.60 | 3.65 | 3.90 | 2.45 | 2,006 |
| 4 | 3.59 | 3.68 | 4.02 | 3.28 | 4,041 |
| 8 | 3.62 | 3.92 | 4.18 | 3.78 | 7,906 |

- Means exclude missing scores independently for each column.
- k=2 and k=4 have 200 scored RAG answers and 198 scored no-RAG answers each.
- k=8 has 199 scored RAG answers and 199 scored no-RAG answers.
- One retry per run did not recover the two missing judgments in each run.
- Scores follow the existing report calculation; out-of-range judge values are retained.

## Direct comparison of RAG answers

| Comparison | Questions scored in both | Higher k wins | Ties | Higher k losses | Mean correctness change | Paired bootstrap 95% interval |
|---|---|---|---|---|---|---|
| 4 versus 2 | 200 | 38 | 125 | 37 | +0.03 | -0.13 to +0.19 |
| 8 versus 4 | 199 | 47 | 130 | 22 | +0.26 | +0.09 to +0.43 |
| 8 versus 2 | 199 | 59 | 112 | 28 | +0.28 | +0.11 to +0.46 |

- Intervals use 10,000 paired bootstrap resamples of question-level score differences, seed 42.
- They describe variation across these questions, not repeated generation or judging.
- k=8's context began with exactly the k=4 context for all 200 questions.
- k=8's context also began with exactly the k=2 context for all 200 questions.
- The experiment therefore added examples without changing earlier retrieved chunks.

## Correctness by task type

| Task type | k=2 | k=4 | k=8 |
|---|---|---|---|
| code | 3.14 | 3.66 | 4.24 |
| creative | 3.76 | 3.59 | 3.97 |
| math | 3.17 | 2.86 | 3.14 |
| other | 3.07 | 3.41 | 3.45 |
| planning | 3.93 | 3.86 | 4.07 |
| roleplay | 3.89 | 3.82 | 3.89 |
| trivia | 4.61 | 4.57 | 4.75 |

- Task types have 28–29 questions; k=8 planning has 27 scored answers.
- Code shows the largest k=4 to k=8 gain: +0.59.
- Math remains below its no-RAG baseline at k=8.
- Other and roleplay change little between k=4 and k=8.

## Interpretation

- k=8 is the best setting tested on this evaluation set.
- k=4 versus k=2 is inconclusive overall; gains and losses nearly cancel.
- k=8 improves both correctness and helpfulness over k=4.
- The no-RAG means vary only from 3.59 to 3.62, smaller than the observed k=8 gain.
- More examples still cause regressions: k=8 loses to k=4 on 22 questions.
- One checked improvement: the double-yolk egg problem changes from an incorrect 22 yolks at k=4 to the correct 17 at k=8.
- k=8 roughly doubles retrieved context characters versus k=4; actual token cost and latency were not measured.
- Prefer k=8 for a follow-up trial, especially code; these results do not establish that larger k always helps.
- Confirm on a fresh held-out set before treating k=8 as a general improvement.

## Judge limitations

- The prompt requests correctness and helpfulness scores of 1–5, but the JSON schema does not enforce bounds.
- k=2 has one correctness score of 0.
- k=4 has one correctness score of 0 and one helpfulness score of 0.
- Context relevance also contains 0 values despite retrieved context being present.
- Context relevance contains scores of 8: two each at k=2 and k=4, and thirteen at k=8.
- Treat the reported context means cautiously; they are not clean 1–5 ratings.
- Some judge notes conflict with their numeric scores; no full human audit was performed.
- The k=8 advantage over k=4 remains about +0.25 after clamping correctness to 1–5.
- The judge compares answers to dataset references, which can penalize valid alternative answers.
- 91 k=8 contexts exceed 8,000 characters; the judge fix matters for this experiment.
- Earlier results used the old context limit and should not be treated as a controlled comparison with these runs.

## Reproduce

```sh
.venv/bin/convo eval report --run-id rag-k2-20261120 --markdown
.venv/bin/convo eval report --run-id rag-k4-20261120 --markdown
.venv/bin/convo eval report --run-id rag-k8-20261120 --markdown
```

- Stored answers and scores remain in Snowflake `EVAL_RUNS` under the run IDs above.
- A local analysis snapshot is in ignored `data/rag-k-20261120.json`.
