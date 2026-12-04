# Structure-aware answer segments versus truncation

- Historical results below retain the original scoring; current CLI reports exclude out-of-range scores and use only scored pairs for win/tie/loss.

- Run on 2026-11-20 over the same 200 held-out questions.
- Previous run: `rag-k8-20261120`; questions capped at 600 characters, answers at 1,200.
- New run: `rag-structure-k8-v2-20261120`; complete questions, all answer segments searchable.
- Both retrieve eight hits with no task-type filter.
- Generator: `mistral-7b`, temperature 0, 600 output tokens.
- Judge: `llama3.3-70b`, temperature 0; full retrieved context.

## Implementation

- One Python SQL function splits answers into segments of at most 1,200 characters.
- Paragraphs and fenced code blocks remain intact when they fit.
- Oversized blocks fall back to newline, space, then character boundaries.
- Adjacent small pieces merge when they fit.
- No overlap, reranker, extra dependency, or additional model call.
- Each segment retains `pair_id`, `conv_id`, and zero-based `segment_idx`.
- Complete questions repeat with each answer segment.
- Corpus grows from 52,401 pairs to 81,179 segments.
- An initial attempt was stopped to correct preservation of unclosed code fences; only the v2 run is analyzed.

## Results

| Metric | Previous truncation | Structure-aware |
|---|---|---|
| RAG correctness | 3.92 | 3.82 |
| RAG helpfulness | 4.18 | 4.04 |
| RAG context relevance | 3.78 | 3.66 |
| No-RAG correctness | 3.62 | 3.60 |
| Mean retrieved context characters | 7,906 | 9,152 |
| Scored RAG answers | 199 | 200 |
| Scored no-RAG answers | 199 | 199 |

- Means exclude missing judgments independently.
- One retry did not recover the new run's missing no-RAG judgment.
- Context is about 16% longer despite the same answer-segment size and k.
- This is not a strictly equal-context-budget experiment.
- Complete questions, access to later answer segments, and segmentation all change together.

## Direct paired correctness comparison

- 199 questions have RAG correctness scores in both runs.
- New segments win on 20, tie on 147, and lose on 32.
- Mean change: -0.106 points.
- Paired bootstrap 95% interval: -0.26 to +0.05.
- Bootstrap uses 10,000 question-level resamples, seed 42.
- This interval does not account for repeated generation or judge variation.

| Task type | Previous | Structure-aware |
|---|---|---|
| code | 4.24 | 4.00 |
| creative | 3.97 | 3.90 |
| math | 3.14 | 3.34 |
| other | 3.45 | 3.66 |
| planning | 4.07 | 3.93 |
| roleplay | 3.89 | 3.39 |
| trivia | 4.75 | 4.54 |

## Interpretation

- No measured overall improvement; the previous truncated k=8 pipeline scores better.
- Math and other improve, while code and roleplay decline.
- The interval includes zero, so the overall decline is inconclusive.
- Longer context did not produce better aggregate answers in this run.
- Segments can omit earlier reasoning; structural boundaries do not guarantee self-contained examples.
- Multiple segments from one pair can occupy retrieval slots; diversity was not controlled.
- These are possible explanations, not measured causes.
- Keep the implementation simple, but do not claim this is a quality improvement.
- Prefer the previous truncation for quality based on current evidence; retain this result as an experiment.
- Existing judge limitations remain: invalid scores, noisy judgments, and reference-answer bias.
- Context relevance means use the existing report calculation and should be treated cautiously.

## Reprint

```sh
.venv/bin/convo eval report --run-id rag-k8-20261120 --markdown
.venv/bin/convo eval report --run-id rag-structure-k8-v2-20261120 --markdown
```

- Answers and judgments remain in Snowflake `EVAL_RUNS`.
- Local score snapshot: ignored `data/rag-structure-20261120.json`.
- Search is currently rebuilt with the new segmentation implementation.
- Existing eight local tests pass.
- Additional checks verified size limits and preservation of text for short, long, fenced, and unclosed-fence inputs.
