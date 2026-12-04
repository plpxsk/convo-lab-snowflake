# Previous experiment: original RAG baseline

Run `rag-20261113` on 2026-11-13. Rerun with `make eval`; reprint with `convo eval report`.

- Follow-up: [retrieval count experiment, k = 2, 4, 8](rag-k.md) on 2026-11-20.

## Setup

- Questions: `EVAL_200` (held out from the search index).
- Generator: `mistral-7b`, temperature 0, 600 output tokens, same for both variants.
- RAG: top 4 pairs from `CONVO_SEARCH`, no task-type filter.
- Judge: `llama3.3-70b`, temperature 0, scores 1-5 against the dataset's reference answer.
- Win / tie / loss: share of questions where RAG's correctness score is above / equal to / below no-RAG's.

## Results

| task_type | n | no_rag correct | rag correct | no_rag help | rag help | rag context | win | tie | loss |
|---|---|---|---|---|---|---|---|---|---|
| code | 29 | 3.18 | 3.66 | 3.75 | 3.90 | 3.55 | 0.31 | 0.62 | 0.03 |
| creative | 29 | 3.83 | 3.62 | 4.31 | 4.07 | 3.62 | 0.17 | 0.59 | 0.24 |
| math | 29 | 3.21 | 3.00 | 3.52 | 3.52 | 3.66 | 0.24 | 0.55 | 0.21 |
| other | 29 | 3.14 | 3.45 | 3.31 | 3.76 | 3.24 | 0.34 | 0.45 | 0.21 |
| planning | 28 | 4.04 | 3.89 | 4.48 | 4.32 | 2.93 | 0.14 | 0.57 | 0.25 |
| roleplay | 28 | 3.43 | 3.89 | 4.32 | 4.36 | 2.86 | 0.32 | 0.39 | 0.29 |
| trivia | 28 | 4.61 | 4.64 | 4.39 | 4.50 | 3.07 | 0.07 | 0.79 | 0.14 |
| ALL | 200 | 3.63 | 3.73 | 4.01 | 4.06 | 3.28 | 0.23 | 0.57 | 0.20 |

## Findings

- Overall, retrieval barely helps: correctness 3.63 to 3.73, with 23% wins against 20% losses.
- Code gains most: +0.48 correctness, 31% wins and 3% losses.
- Roleplay (+0.46) and other (+0.31) also gain, but with many losses too.
- Math, creative and planning get slightly worse with retrieval.
- Math losses are similar-looking word problems with different numbers; the model copies the wrong calculation.
- Retrieval quality matters: RAG answers score 3.92 when the judge rates the context 4 or more (129 questions), and 3.38 otherwise (71).
- Trivia has little room to improve: no-RAG already scores 4.61.

## Caveats

- 28-29 questions per type: a difference of 0.2 is within noise. Only the code result looks solid.
- One judge, one run, no human spot check of the judgments yet (the plan asks for 10).
- 2 no-RAG answers got no score (the judge returned nothing, also on retry); they are left out of the means.
- The judge rewards matching the reference, which penalises valid but different creative answers.

## Ideas to try

- Retrieve only when the top hit is a close match, or filter by task type.
- Use retrieval for code only.
- Split long answers into chunks instead of truncating at 1,200 characters.
