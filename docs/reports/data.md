# Data foundation: findings

## Data flow

```text
Hermes 3 Parquet → RAW_STAGE → RAW_CONVERSATIONS → TURNS → QA_PAIRS
                                    │
                                    └→ SAMPLE_50K → CONV_TAGS

QA_PAIRS + CONV_TAGS → EVAL_200 → EVAL_RUNS (answers + judge scores)
                    → SEARCH_CORPUS → CONVO_SEARCH
TURNS + CONV_TAGS    → TRAIN_CODE_3K → local MLX train/valid JSONL
```

- Refreshed: **2026-11-20, 2:15 PM EST**; live SELECTs, no rebuild or retagging.
- Query warehouse: **`CONVO_WH`**; database/schema: **`CONVO_DB.CORE`**; role: `CONVO_ROLE`.
- Warehouse supplies compute; tables live in the database/schema, independently of it.
- Input: `NousResearch/Hermes-3-Dataset`, Hugging Face Parquet conversion (`refs/convert/parquet`); see [downloader](../../scripts/download_dataset.py) and [loader](../../scripts/load_raw.py).
- Recheck: `make report-data` (prints current stats; report and snapshot are updated separately).
- Evidence: [executed SQL, results and query IDs](data-snapshot.json); [reusable queries](../../sql/report_data.sql).

## Full dataset

- Sources: `RAW_CONVERSATIONS`, `TURNS`, `QA_PAIRS`, `SAMPLE_50K`; warehouse `CONVO_WH`.
- Transformations: [flattening and sampling SQL](../../sql/04_flatten.sql).

| Table | Rows | Grain |
|---|---:|---|
| `RAW_CONVERSATIONS` | 958,829 | conversation |
| `TURNS` | 2,742,844 | message, including system messages |
| `QA_PAIRS` | 1,011,846 | human question + following GPT answer |
| `SAMPLE_50K` | 50,000 | conversation ID; seeded hash |

- Messages per conversation: median 3, mean 2.86, max 59; 6,959 have more than 6.
- System messages present in 719,152 conversations (75%).
- Mean lengths in `QA_PAIRS`: question 373, answer 1,074, system prompt 100 characters.
- System-prompt mean excludes NULLs and is weighted by Q/A pairs.

For **real conversation examples**, see [below](#conversation-examples).

## Tags on the 50k sample

- Sources: `CONV_TAGS` joined to `SAMPLE_50K` for coverage; warehouse `CONVO_WH`.
- Model stored in rows: `llama3.1-8b`; tagging logic: [SQL](../../sql/05_tag.sql).

| Task | Conversations | Unsafe |
|---|---:|---:|
| math | 18,706 | 0 |
| trivia | 10,365 | 9 |
| code | 8,400 | 19 |
| creative | 6,724 | 34 |
| other | 2,808 | 65 |
| planning | 2,166 | 1 |
| roleplay | 747 | 8 |

- Tagged: 49,916 / 50,000; 84 lack stored tags (current SQL skips unparseable replies).
- Unsafe: 136 (0.27% of tagged rows); excluded from search, eval and training.
- Code: 17% of sample; Python 3,216 (38% of code), JavaScript 901, SQL 389.

## Derived slices

- Historical snapshot below predates the segmentation rebuild and later evaluation runs.
- The latest search build has 81,179 segments; current evaluation results are in [the main RAG report](rag-eval.md).

- Sources: tables below; warehouse `CONVO_WH`; counts checked live.

| Output | Rows | Build source / rule |
|---|---:|---|
| `EVAL_200` | 200 | `QA_PAIRS` + sample + tags; single Q/A, 28–29 per task |
| `EVAL_RUNS` | 400 | Generated answers and judge scores for eval questions |
| `SEARCH_CORPUS` | 52,401 | `QA_PAIRS` + tags; excludes unsafe and eval IDs |
| `TRAIN_CODE_3K` | 3,000 | `TURNS` + sample + tags; filtered, deduplicated code conversations |

- Build logic: [eval](../../sql/06_eval_split.sql), [search](../../sql/07_search_service.sql), [training](../../convo/curate.py).
- `CONVO_SEARCH` indexes `SEARCH_CORPUS`; service health/index freshness was not rechecked.
- Training export uses a 90/10 split (2,700 / 300); local files were not regenerated.

## Caveats

- Sources: live `CONV_TAGS` counts; [tagging prompt](../../sql/05_tag.sql); warehouse `CONVO_WH`.
- Tagger sees only the first 800 characters of the first human message.
- Code language is `none` for 917 conversations and `unknown` for 328.
- Historical 20-row spot check found word lists labeled `math`; no new quality audit performed.
- Unsafe labels are model judgments, not a safety guarantee.
- Original timing/token estimates lack retained query evidence; omitted from refreshed findings.

## Table metadata

- Source: `CONVO_DB.INFORMATION_SCHEMA.TABLES` and `COLUMNS`; warehouse `CONVO_WH`.
- All tables: `CONVO_DB.CORE`; created **2026-11-13**; times below are **EST**.
- Keys describe row identity; no primary-key enforcement is implied.
- MiB = reported table bytes / 1,048,576; excludes historical storage.

| Table | Grain / logical key | Main contents | MiB | Created | Last altered |
|---|---|---|---:|---|---|
| `CONV_TAGS` | tagged conversation; `conv_id` | `task_type`, `language`, `unsafe`, `model`, `tagged_at` | 0.45 | 16:15:29 | 16:17:31 |
| `EVAL_200` | eval question; `eval_id` | `question`, `reference`, task/language | 0.14 | 16:17:33 | 16:17:35 |
| `EVAL_RUNS` | answer; `run_id, variant, eval_id` | Model, answer, context, scores, notes | 0.59 | 16:17:35 | 16:25:22 |
| `QA_PAIRS` | Q/A pair; `pair_id` | `conv_id`, `question`, `answer`, `system_prompt` | 542.10 | 16:14:51 | 16:14:57 |
| `RAW_CONVERSATIONS` | conversation; `id` | `conversations` VARIANT, `loaded_at` | 514.18 | 15:32:57 | 15:58:14 |
| `SAMPLE_50K` | sample member; `conv_id` | Seeded selection (42) | 0.29 | 16:14:57 | 16:14:58 |
| `SEARCH_CORPUS` | search pair; `pair_id` | `conv_id`, task/language, `chunk` | 25.57 | 16:17:37 | 16:17:41 |
| `TRAIN_CODE_3K` | training member; `conv_id` | `language`, `n_turns`, `total_chars` | 0.03 | 16:20:17 | 16:20:20 |
| `TURNS` | message; `conv_id, turn_idx` | `role`, `text`, `n_chars` | 498.79 | 16:14:45 | 16:14:51 |

- `LAST_ALTERED` can include DDL, DML or background maintenance; it is not a script-run log.
- `RAW_CONVERSATIONS` creation at 15:32:57 EST is evidence of table creation, not the exact invocation time of `01_setup.sql`.
- Join conversations via `RAW_CONVERSATIONS.id = other.conv_id`; eval uses `eval_id` for the same conversation ID.

## Conversation examples

Ten sampled conversation openings from the input Parquet files. Ellipses indicate omitted text; system messages are omitted.

1. **User:** What is the smallest prime gap between consecutive primes greater than one million?  
   **Assistant:** A prime gap is the difference between two consecutive prime numbers. To find the smallest prime gap … we can use a prime-generating algorithm such as the Sieve of Eratosthenes…

2. **User:** Can you analyze data  
   **Assistant:** Yes, I can help you analyze data! I have knowledge of various data analysis techniques and tools…

3. **User:** …complete the assistant answer below, only send the completion based on the system instructions…  
   **Assistant:** Here's how you can add Python and Jupyter Notebook to the system path: 1. Open the Start menu and search for "Environment Variables"…

4. **User:** …complete the assistant answer below, only send the completion based on the system instructions…  
   **Assistant:** Here's a descriptive answer for using pytube in Python with code examples and outputs: Pytube is a Python library that allows you to download YouTube videos easily…

5. **User:** Can you write a poem for me that captures the beauty of spring, highlighting the blooming flowers, chirping birds, and the warmth of the sun?  
   **Assistant:** Certainly, here is a poem that encapsulates the essence of spring: "In the radiant heart of Spring's grand arrival, / A symphony of life begins anew…"

6. **User:** Answer the question...where did they film the zookeeper's wife??  
   **Assistant:** To find the answer to your question, I will perform the following steps: 1. Determine what the movie "The Zookeeper's Wife" is about…

7. **User:** mahesh marks an article 15 % above the cost price of rs . 540 . what must be his discount percentage if he sells it at rs . 457 ?  
   **Assistant:** First, let's calculate the marked price of the article. Marked price = Cost price + (15% of Cost price)…

8. **User:** Can you guide me through the process of setting up voice control on my iPhone?  
   **Assistant:** Indeed, I can guide you in that, though it's not quite as magical as casting a spell. Here are the steps: 1. Open the "Settings" app…

9. **User:** Write a set of 10 questions about The Sims, and for each question, 1 correct answer and 3 incorrect answers.  
   **Assistant:** 1) What is the main objective of The Sims games? A. To control daily lives of virtual people called "Sims"…

10. **User:** i want short whatsapp CHAHAT with funny plot twist oh no aahahaha hilalarious moments in it unexpected funny confessions  
    **Assistant:** Sure, here's a playful and funny WhatsApp chat story about "CHAHAT"… **Anya:** Hey CHAHAT! Guess what? 😸…
