# Architecture

convo-lab is a Python CLI (`convo`) that drives Snowflake SQL and Cortex AI for data, RAG, evaluation and an agent, plus MLX on a Mac for LoRA fine-tuning.

- **Data lives in Snowflake:** numbered SQL files turn ~959k raw conversations into turns, Q/A pairs, a tagged 50k sample, a held-out eval set and a Cortex Search index.
- **Python stays thin:** each `convo` module is a small wrapper that builds a prompt or a SQL statement and sends it through one Snowflake connection; heavy work (generation, judging) runs set-based inside Snowflake.
- **One eval table for everything:** every answer source (Cortex with/without RAG, local MLX base/LoRA) is stored as a `variant` in `EVAL_RUNS` and scored by the same LLM judge, so results compare directly.

## Big picture

```
Hugging Face Parquet ──download──> data/raw/ ──PUT/COPY──> RAW_CONVERSATIONS
                                       │                          │ sql/04-07
                                       │               TURNS, QA_PAIRS, SAMPLE_50K,
                                       │               CONV_TAGS, EVAL_200, SEARCH_CORPUS
                                       │                          │
                                       │                 CONVO_SEARCH (Cortex Search)
                                       │                          │
          mlx/data/*.jsonl <──curate── TRAIN_CODE_3K       convo search / ask / agent
                 │                                                │
          convo train (MLX LoRA) ──> mlx/adapters/         convo eval ──> EVAL_RUNS
                 └──────────── convo eval local ──────────────────┘
```

## Repository layout

| Path | Role |
|---|---|
| `convo/` | Python package and `convo` CLI |
| `sql/` | Numbered Snowflake scripts, run in order |
| `scripts/` | One-off tools: download, load, run SQL, spend, smoke tests |
| `mlx/` | LoRA config, exported training data, adapters, logs |
| `config.toml` | Non-secret settings: roles, warehouse, model names, MLX base model |
| `.env` | Credentials: account, user, private key path |
| `Makefile` | Named entry points for every step |
| `tests/test_pure.py` | Unit tests for pure helpers (no Snowflake) |

## Configuration and connection

- `config.toml` holds everything non-secret; `.env` holds credentials.
- Model choice is by role (`generate`, `tag`, `judge`, `agent`), so code never hardcodes a model name.
  - Exception: `sql/05_tag.sql` hardcodes `llama3.1-8b`, with a comment pointing to `[models].tag`.

```toml
# config.toml
[models]
generate = "mistral-7b"   # same family as the MLX fine-tune base
tag = "llama3.1-8b"
judge = "llama3.3-70b"
agent = "llama3.3-70b"
```

```python
# convo/config.py
@cache
def settings() -> dict:
    return tomllib.loads(CONFIG_FILE.read_text())
```

- `convo/db.py` opens a session as the service user `CONVO_APP` with key-pair auth.
- `read_only=True` drops to the SELECT-only role, used by the agent's SQL tool.

```python
# convo/db.py
def connect(read_only: bool = False) -> sf.SnowflakeConnection:
    conn = sf.connect(**connect_kwargs())
    if read_only:
        cur = conn.cursor()
        cur.execute(f"USE ROLE {settings()['snowflake']['reader_role']}")
        cur.execute("USE SECONDARY ROLES NONE")
    return conn
```

## Snowflake setup and security

`sql/00_bootstrap.sql` runs once as ACCOUNTADMIN (via `scripts/run_sql.py --admin-user`):

| Object | Purpose |
|---|---|
| `CONVO_WH` | X-Small warehouse, auto-suspend 60 s |
| `CONVO_RM` | Resource monitor, 5-credit quota, suspends the warehouse |
| `CONVO_DB.CORE` | The only schema |
| `CONVO_ROLE` | App role: schema owner rights, `CORTEX_USER`, `ACCOUNT_USAGE` read |
| `CONVO_READER` | SELECT-only on current and future tables/views |
| `CONVO_APP` | Service user, key-pair only, granted both roles |

- Everything after bootstrap runs as `CONVO_APP`.
- `CONVO_RM` caps warehouse credits only, not Cortex token charges.

## Data pipeline (SQL)

### Load

- `scripts/download_dataset.py` fetches the HF Parquet conversion (~730 MB) to `data/raw/`.
- `scripts/load_raw.py` PUTs the files to `@RAW_STAGE` and COPYs them into `RAW_CONVERSATIONS`.
- IDs are `<file>-<row>`, so they are stable across reloads.

```sql
-- scripts/load_raw.py
COPY INTO RAW_CONVERSATIONS (id, conversations)
FROM (
    SELECT REPLACE(SPLIT_PART(METADATA$FILENAME, '/', -1), '.parquet', '')
           || '-' || LPAD(METADATA$FILE_ROW_NUMBER, 6, '0'),
           $1:conversations
    FROM @RAW_STAGE/parquet/
)
```

- `sql/02_hf_access.sql` + `sql/03_ingest_hf.sql` are a paused alternative that loads straight from Hugging Face (needs external access).

### Build tables (`make build-data`, `make build-search`)

| Script | Creates | Notes |
|---|---|---|
| `04_flatten.sql` | `TURNS`, `QA_PAIRS`, `SAMPLE_50K` | Plain SQL, full dataset |
| `05_tag.sql` | `CONV_TAGS` | Cortex call per sample row; incremental |
| `06_eval_split.sql` | `EVAL_200`, `EVAL_RUNS` | `EVAL_RUNS` is never dropped |
| `07_search_service.sql` | `SEARCH_CORPUS`, `CONVO_SEARCH` | Excludes eval and unsafe rows |

`04_flatten.sql` explodes the JSON array into one row per turn:

```sql
CREATE OR REPLACE TABLE TURNS AS
SELECT r.id AS conv_id, t.index::INT AS turn_idx,
       t.value:from::STRING AS role,      -- system | human | gpt
       t.value:value::STRING AS text, ...
FROM RAW_CONVERSATIONS r, LATERAL FLATTEN(r.conversations) t;
```

- `QA_PAIRS` joins each human turn to the following gpt turn, plus the system prompt.
- `SAMPLE_50K` is fixed by `ORDER BY HASH(id, 42)`, so it is deterministic.

`05_tag.sql` classifies the first question of each sampled conversation with structured output:

```sql
AI_COMPLETE(
  model => 'llama3.1-8b',
  prompt => 'Classify the user request below. ...' || question,
  response_format => {'type': 'json', 'schema': {... 'task_type': {'enum': [...]}, 'language', 'unsafe'}}
)
```

- Only rows missing from `CONV_TAGS` are tagged, so re-runs are cheap.
- Unparseable replies are skipped, not stored.

`06_eval_split.sql` picks 200 single-turn, safe questions, round-robin over task types:

```sql
ROW_NUMBER() OVER (PARTITION BY g.task_type ORDER BY HASH(p.conv_id, 42)) AS rank_in_type
...
ORDER BY rank_in_type, task_type
LIMIT 200;
```

`07_search_service.sql` builds the retrieval index:

```sql
CREATE OR REPLACE CORTEX SEARCH SERVICE CONVO_SEARCH
  ON chunk
  ATTRIBUTES task_type, language
  WAREHOUSE = CONVO_WH
  TARGET_LAG = '1 day'
  AS SELECT pair_id, conv_id, segment_idx, task_type, language, chunk FROM SEARCH_CORPUS;
```

- `chunk` = complete question + an answer segment of at most 1,200 characters.
- `convo/chunk.py` is the shared splitter; `scripts/run_sql.py` embeds its source into the SQL function through an include marker.
- Paragraphs and fenced code remain together when they fit; oversized blocks split at line/word boundaries.
- Each row retains `pair_id`, `conv_id`, and zero-based `segment_idx`.
- The latest corpus contains 81,179 segments; see the [current report](reports/rag-eval.md).
- `EVAL_200` is excluded from both the index and training data, by conversation ID; duplicate text across different IDs is not ruled out.

## Python modules

| Module | Responsibility |
|---|---|
| `cli.py` | Typer commands; opens connections, prints with Rich |
| `config.py` | `settings()` and `.env` loading |
| `db.py` | Snowflake connection (normal or read-only) |
| `cortex.py` | `complete()` wrapper over `AI_COMPLETE` |
| `chunk.py` | Shared answer splitter deployed as a Snowflake Python function |
| `search.py` | `search()` over `CONVO_SEARCH` |
| `ask.py` | RAG prompt building and answering |
| `eval.py` | Eval harness: generate, judge, report |
| `agent.py` | JSON tool-calling loop with SQL and search |
| `curate.py` | Training table and JSONL export |
| `train.py` | MLX training and local generation |

- `cli.py` imports heavy modules inside each command, so `convo --help` stays fast and MLX is only loaded on a Mac.

### Cortex wrapper (`cortex.py`)

```python
def complete(cur, model: str, prompt: str, *, max_tokens: int = 512, temperature: float = 0.0) -> str:
    params = json.dumps({"max_tokens": max_tokens, "temperature": temperature})
    out = cur.execute(
        "select ai_complete(%s, %s, parse_json(%s))", (model, prompt, params)
    ).fetchone()[0]
    ...  # AI_COMPLETE returns a JSON-encoded string when params are given
```

- Uses `AI_COMPLETE`; legacy `SNOWFLAKE.CORTEX.COMPLETE` is blocked on new accounts.

### Search (`search.py`)

```python
def search(cur, query: str, *, task_type: str | None = None, k: int | None = None) -> list[dict]:
    if k is None:
        k = settings()["retrieval"]["k"]
    request = {"query": query[:2000], "columns": COLUMNS, "limit": k}
    if task_type:
        request["filter"] = {"@eq": {"task_type": task_type}}
    raw = cur.execute(
        "SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW(%s, %s)", (service_name(), json.dumps(request))
    ).fetchone()[0]
    return json.loads(raw)["results"]
```

### RAG (`ask.py`)

- Retrieve top-k answer segments, paste them as examples into the prompt, call the `generate` model.
- `use_rag=False` gives the no-RAG baseline with the same instruction.

```python
def ask(cur, question, *, task_type=None, k=None, use_rag=True) -> tuple[str, list[dict]]:
    hits = search(cur, question, task_type=task_type, k=k) if use_rag else []
    prompt = build_prompt(question, hits)
    answer = cortex.complete(cur, cortex.model("generate"), prompt, max_tokens=MAX_TOKENS)
    return answer.strip(), hits
```

## Evaluation (`eval.py`)

Flow for `convo eval run`:

1. Read `EVAL_200` questions.
2. Build `no_rag` and `rag` prompts in Python (search runs per question).
3. Stage prompts in a temp table; generate all answers in one `INSERT ... SELECT AI_COMPLETE(...)`.
4. Judge every unscored row in one set-based query; write scores back with `UPDATE`.
5. Report means and win/tie/loss by task type.

```python
# store_answers: one set-based generation per variant
INSERT INTO EVAL_RUNS (run_id, variant, model, eval_id, task_type, context, answer)
SELECT %s, %s, %s, eval_id, task_type, context,
       TRIM(AI_COMPLETE(%s, prompt, PARSE_JSON(%s))::STRING)
FROM EVAL_STAGING
```

- The judge prompt is filled in SQL with nested `REPLACE` calls, and uses `response_format` with a JSON schema.
- Scores: `correctness`, `helpfulness`, `context_relevance` (1–5) plus notes.
- Invalid or out-of-range verdicts keep NULL scores; `convo eval judge --run-id NAME` retries missing and invalid stored judgments.
- Reports ignore out-of-range legacy scores and show scored/missing correctness pairs.
- Win/tie/loss excludes pairs missing either correctness score.
- Search, ask, eval, and agent use `[retrieval].k` (8); CLI overrides are available for search, ask, and eval.
- `start_run()` in `cli.py` refuses to overwrite an existing run's variants unless `--replace`.

The report compares two variants of one run:

```sql
-- REPORT_SQL
FROM scores b  -- CTE replaces out-of-range scores with NULL
JOIN scores n ON n.run_id = b.run_id AND n.eval_id = b.eval_id
WHERE b.run_id = %s AND b.variant = %s AND n.variant = %s
GROUP BY ROLLUP (n.task_type)
```

## Agent (`agent.py`)

- A plain loop, no framework: the model replies with one JSON object per step.
- Tools: `run_sql`, `search_examples`, `describe_schema`.
- At most 4 tool calls, then the model must answer.

```python
for step in range(MAX_STEPS + 1):
    reply = cortex.complete(cur, cortex.model("agent"), prompt, max_tokens=1500)
    call = parse_reply(reply)                     # tolerant of code fences
    if "final" in call:
        return str(call["final"]), trace
    result = run_tool(cur, reader_cur, call)[:RESULT_CHARS]
    prompt += f"\nYou: {json.dumps(call)}\nResult: {result}\n"
```

SQL safety has three layers:

- `check_sql()` allows a single `SELECT`/`WITH` statement only.
- The query runs on a second connection under `CONVO_READER` with secondary roles off.
- It is wrapped in `LIMIT 50` with a 60 s statement timeout.

```python
def run_sql(reader_cur, sql: str) -> str:
    sql = check_sql(sql)
    reader_cur.execute(f"SELECT * FROM (\n{sql}\n) LIMIT {MAX_ROWS}")
```

- The schema prompt is read live from `INFORMATION_SCHEMA`, plus hand-written usage notes in `TABLES`.
- Tool errors go back to the model as text, so it can correct itself.

## Fine-tuning (`curate.py`, `train.py`)

### Curate (Snowflake → JSONL)

`build_table()` creates `TRAIN_CODE_3K` from the tagged sample:

- Only the chosen task type, not unsafe, not in `EVAL_200`.
- 2–6 turns, ≤ 6,000 chars total, every answer ≥ 50 chars.
- Deduplicated on the first question's hash; no language over half the set.

```sql
QUALIFY ROW_NUMBER() OVER (PARTITION BY s.first_question_hash ORDER BY s.conv_id) = 1
    AND ROW_NUMBER() OVER (PARTITION BY g.language ORDER BY HASH(s.conv_id, 42)) <= {language_cap}
```

`export_jsonl()` writes `mlx/data/train.jsonl` and `valid.jsonl` (90/10) in chat format.
`to_messages()` folds the system prompt into the first user turn, because the Mistral template rejects a system role:

```python
if turn["from"] == "system":
    system = turn["value"].strip() + "\n\n"
    continue
content = turn["value"]
if system and turn["from"] == "human":
    content, system = system + content, ""
```

### Train and evaluate locally (MLX)

- `train()` shells out to `python -m mlx_lm lora --config mlx/lora_config.yaml`, teeing output to `mlx/logs/`.
- Key LoRA settings: last 16 layers, batch 1 × grad accumulation 4, 2,400 iters, 2,048 max tokens, grad checkpointing, save every 400.
- `generate_answers()` loads the base model (optionally + adapter) and answers eval questions greedily.
- `convo eval local` generates with no Snowflake session open, then reconnects to store `mlx_base` / `mlx_lora` rows and judge them with the same Cortex judge.

```python
# cli.py eval_local
base_answers = mlx_local.generate_answers(rows, model)
lora_answers = mlx_local.generate_answers(rows, model, adapter)
with db.connect() as conn:
    ev.store_answers(cur, run_id, "mlx_base", model, base_answers, generate=False)
    ev.store_answers(cur, run_id, "mlx_lora", f"{model} + LoRA", lora_answers, generate=False)
```

## Supporting scripts

| Script | Purpose |
|---|---|
| `run_sql.py` | Run a `.sql` file statement by statement; `--admin-user` for bootstrap |
| `spend.py` | Credits by service, last 7 days, from `ACCOUNT_USAGE` |
| `test_connection.py`, `test_cortex.py`, `test_search.py` | Smoke tests against the live account |
| `search_suspend.sql`, `search_resume.sql` | Pause or resume `CONVO_SEARCH` serving cost |

## Design choices

- **SQL for data, Python for orchestration:** transforms are reproducible scripts, not notebook state.
- **Determinism:** samples and splits use `HASH(..., 42)`; generation and judging use temperature 0.
- **Cost control:** Cortex runs only on the 50k sample, tags are cached, search can be suspended.
- **No leakage:** `EVAL_200` is excluded from the search corpus and the training table.
- **Least privilege:** service user with key-pair auth; the agent's SQL runs as a read-only role.
