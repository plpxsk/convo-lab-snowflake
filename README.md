# Convo Lab

RAG, evaluation and fine-tuning over a public chat dataset ([Hermes 3](https://huggingface.co/datasets/NousResearch/Hermes-3-Dataset), ~959k conversations), built on Snowflake.

> **Archived, December 2026.**
> Kept as a record

## What was built

- **Data:** loaded all 958,829 conversations into Snowflake; flattened them to turns and question/answer pairs with SQL
- **Tagging:** labelled a 50k sample by task type (code, math, creative, …) with Cortex `AI_COMPLETE`
- **RAG:** `convo ask` answered questions using similar examples retrieved by Cortex Search
- **Eval:** `convo eval` scored answers with and without retrieval on 200 held-out questions, using an LLM judge
- **Agent:** `convo agent` answered questions about the data by choosing between read-only SQL and search
- **Fine-tune prep:** curated ~3k coding conversations for a Mistral 7B LoRA with MLX on a Mac
  - training in separate repo

## Results

- Final run: `rag-structure-k8-v2-20261120`; 200 held-out questions, k=8 answer segments.
- Correctness: **3.60 no-RAG → 3.82 RAG**; helpfulness: **3.99 → 4.04**.
- Biggest gain in code (3.11 → 4.00); planning and roleplay scored lower with retrieval.
- Paragraph/code-aware segmentation did not beat the earlier truncated k=8 run.
- MLX base vs LoRA: separate

## Project record

- [One-page summary](docs/archive/snowflake-record.md) of what was done and what was left

## Docs

| Doc | What it covers |
|---|---|
| [Architecture](docs/architecture.md) | How the pieces fit, with code snippets |
| [Runbook](docs/runbook.md) | Historical setup and run commands |

## Reports

| Report | What it covers |
|---|---|
| [Data](docs/reports/data.md) | Dataset and table snapshot |
| [Agent](docs/reports/agent.md) | Agent demo questions and traces |
| [RAG eval](docs/reports/rag-eval.md) | Final results, limits, links to earlier experiments |


## Repository map

| Path | Contents |
|---|---|
| `convo/` | Python package and `convo` CLI |
| `sql/` | Numbered Snowflake scripts, run in order (`00` → `07`) |
| `scripts/` | Download, load, SQL runner, spend and smoke tests |
| `mlx/` | LoRA config; data, adapters and logs stay local (git-ignored) |
| `config.toml` | Roles, warehouse, model names, retrieval `k` |
| `Makefile` | Named entry point for every step |
| `tests/` | Unit tests for pure helpers |

## What still runs

- The unit tests need no Snowflake connection:

```sh
make test
```
