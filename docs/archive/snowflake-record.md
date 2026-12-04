# Snowflake project record

## Executive summary

**The project was a CLI-based data and AI pipeline on Snowflake for testing whether retrieved conversation examples improve model answers.**
- It loaded the full Hermes 3 dataset, transformed nested conversations with SQL, and used Cortex to classify and search a sample.
- It included a shared evaluation harness and a tool-calling agent that answers questions through SQL and search.
- It measured retrieval changes and exported curated training data for a separate local MLX phase, which remains unfinished.

## 1. Established the data foundation

- Configured warehouse compute, service-user authentication, application access, and a separate read-only role.
- Loaded 958,829 conversations through staged Parquet uploads and `COPY INTO`.
- Used `LATERAL FLATTEN` and joins to derive 2.74 million messages and 1.01 million question/answer pairs.
- Kept full-dataset processing in SQL; limited AI classification to a deterministic 50,000-conversation sample.
- Tagged task type, programming language, and unsafe content with Cortex `AI_COMPLETE`; cached successful tags.

## 2. Built retrieval, generation, and an agent

- Indexed tagged examples with Cortex Search; excluded unsafe-tagged and held-out evaluation conversations.
- Built CLI search and RAG generation using Cortex-hosted Mistral 7B.
- Tested retrieval counts of 2, 4, and 8; adopted 8 as the shared default.
- Added paragraph/code-aware answer segmentation; retained full questions and searchable answer segments.
- Implemented a Cortex-powered agent that chooses SQL or search and prints tool traces.
- Restricted agent SQL with read-only privileges, a row limit, timeout, and tool-call cap.

## 3. Measured quality and prepared training data

- Held out 200 questions across seven task types; generated answers with and without retrieval.
- Used Llama 3.3 70B to judge correctness, helpfulness, and context relevance; persisted results for reporting and retries.
- Added score validation and reporting that handles missing judgments explicitly.
- Latest segmented run: correctness **3.60 without retrieval → 3.82 with retrieval**; strongest gain in code.
- Segmentation did not outperform the earlier truncated k=8 run; more elaborate chunking was not automatically better.
- Curated 3,000 coding conversations; exported a 2,700/300 train/validation split for local MLX fine-tuning.

## 4. Operational choices and unfinished work

- Used X-Small compute, auto-suspend, a warehouse credit monitor, metering queries, and search suspend/resume controls.
- Kept orchestration in Python/SQL and the CLI; no dashboard or managed Cortex Agents implementation.
- Left direct Hugging Face ingestion through Snowpark/external access as a paused alternative.
- Local MLX training and base-versus-LoRA evaluation were planned but not completed.
- Warehouse credit limits do not cap Cortex charges; model tags and judge scores remain imperfect.

## References

- [Current results and previous experiments](../reports/rag-eval.md) · [Architecture](../architecture.md)
