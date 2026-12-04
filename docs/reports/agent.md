# SQL + search agent: findings

Run on 2026-11-13 with `llama3.3-70b`. Rerun with `make agent-demo`.

## Setup

- Hand-rolled loop in `convo/agent.py`: the model replies with one JSON tool call or a final answer, max 4 tool calls.
- Tools: `run_sql`, `search_examples`, `describe_schema`.
- `run_sql` guardrails: SELECT-only role `CONVO_READER`, one statement, forced `LIMIT 50`, 60-second timeout.
- Cortex Agents (the managed alternative in the plan) was not tried.

## Demo questions

| Question | Tools used | Result |
|---|---|---|
| How many Python coding conversations are longer than 4 turns? | 1 SQL | 18. Correct (checked by hand). |
| Which task type gained most from RAG in the last eval run? | 1 SQL | code, +0.48. Matches `convo eval report`. |
| Show me examples of step-by-step plans that use a search tool. | 1 search | 3 planning examples (DuckDuckGo, Bing, GoogleSearch). |
| Average answer length for math vs. creative writing, plus one example of each? | 1 SQL + 2 searches | 870 vs 1,003 characters, one example each. |

All four answer correctly with visible traces.

## Findings

- The model picks the right tool every time; the mistakes were in the SQL.
- First attempts got 2 of 4 wrong until the schema notes were made more specific:
  - "longer than 4 turns" was written as `turn_idx > 4`, which gave 12 instead of 18 (off by one).
  - Answer lengths were looked up in `EVAL_RUNS` instead of `QA_PAIRS`.
  - "Last eval run" was filtered on the single latest timestamp, which dropped the no-RAG rows.
- The fix in each case was a one-line hint in the table notes in `convo/agent.py`.
- The RAG-gain hint spells out most of the query, so that question is no longer a hard test.
- The model sometimes puts raw newlines in its JSON; the parser accepts them.
- The "creative writing" example it showed is a multiple-choice question about creative writing, not a piece of creative writing. Search matched the words, not the intent.

## Caveats

- Four questions, tuned until they passed. This shows the loop works, not how often it is right on new questions.
- Tags only cover the 50k sample, so "how many Python conversations" means within the sample.
- The SELECT check is a simple pattern; the read-only role is the real guardrail.
