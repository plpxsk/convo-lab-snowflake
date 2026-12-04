# Runbook (historical)

- How the project was set up and run on Snowflake, kept as a record.
- Snowflake has been disconnected.
- Commands assume the project `.venv` is active.
- Overview and results: [README](../README.md).

## Setup (one time)

Needs Python 3.14 and a Snowflake account where you can use ACCOUNTADMIN once.

1. **Python environment**

   ```sh
   python3.14 -m venv .venv
   source .venv/bin/activate
   pip install -e .   # installs deps + the `convo` CLI
   ```

2. **Key pair for the app user** (kept outside the repo)

   ```sh
   mkdir -p ~/.snowflake && chmod 700 ~/.snowflake
   openssl genrsa 2048 | openssl pkcs8 -topk8 -nocrypt -out ~/.snowflake/convo_lab_rsa_key.p8
   chmod 600 ~/.snowflake/convo_lab_rsa_key.p8
   openssl rsa -in ~/.snowflake/convo_lab_rsa_key.p8 -pubout | grep -v -- ----- | tr -d '\n'
   ```

   Paste the printed public key into `RSA_PUBLIC_KEY` in `sql/00_bootstrap.sql`.

3. **Bootstrap Snowflake as admin.** This creates the X-Small warehouse `CONVO_WH`, the
   resource monitor `CONVO_RM`, `CONVO_DB.CORE`, the non-admin role `CONVO_ROLE`
   (with Cortex access) and the service user `CONVO_APP`. It's safe to re-run.

   ```sh
   python scripts/run_sql.py sql/00_bootstrap.sql --admin-user YOUR_ADMIN_LOGIN
   ```

   It prompts for the password and MFA code. You can also paste the file into a
   Snowsight worksheet and use **Run All**.

4. **Configure `.env`**: copy `.env.example` to `.env` and set `SNOWFLAKE_ACCOUNT`
   to the `ORGNAME-ACCOUNTNAME` value the bootstrap prints last.

5. **Create the landing stage and table**

   ```sh
   python scripts/run_sql.py sql/01_setup.sql
   ```

6. **Smoke test**: session info plus one tiny `AI_COMPLETE` call per model in `config.toml`

   ```sh
   python scripts/test_connection.py   # or: convo check
   ```

Model names live in `config.toml` (`[models]`). LLM calls use `AI_COMPLETE`; the legacy
`SNOWFLAKE.CORTEX.COMPLETE` is blocked on new accounts.

From here on, everything runs as `CONVO_APP` with no admin login. To run SQL files:

```sh
python scripts/run_sql.py sql/01_setup.sql
```

## Get the dataset

```sh
make download-dry-run   # list the 4 Parquet files (~730 MB), download nothing
make download           # fetch them to data/raw/default/train/ (resumable)
make load               # PUT to @RAW_STAGE, COPY INTO RAW_CONVERSATIONS (958,829 rows)
make download-model     # MLX base model from config.toml (~4.1 GB, HF cache)
```

The same local Parquet files feed the MLX step.
`sql/02_hf_access.sql` + `sql/03_ingest_hf.sql` are a paused alternative that loads
straight from Hugging Face inside Snowflake (needs external access, which trial
accounts may not allow).

## Build the tables and search index

Run once after `make load`. Each step is safe to re-run.

```sh
make build-data     # sql/04-06: TURNS, QA_PAIRS, SAMPLE_50K, CONV_TAGS, EVAL_200, EVAL_RUNS
make build-search   # sql/07: SEARCH_CORPUS + the CONVO_SEARCH Cortex Search service
```

- `make build-data` tags the 50k sample with Cortex: about 1.7 credits and 2 minutes the first time.
- Search rebuild uses the Python splitter in `convo/chunk.py`; run through `make build-search` to include its source.
- Tags are cached in `CONV_TAGS`; a re-run only tags missing rows. To retag, `DROP TABLE CONV_TAGS` first.
- `make build-search` indexes answer segments (81,179 in the latest build); embedding cost depends on corpus size. Wait a minute or two before the first query.
- `EVAL_RUNS` is never dropped by these scripts.

## Use it

```sh
convo search "reverse a linked list" --type code
convo ask "How do I reverse a string in Python?" --type code
convo ask "How do I reverse a string in Python?" --no-rag
convo agent "How many Python coding conversations are longer than 4 turns?"
```

- Search, ask, eval, and agent default to `[retrieval].k` in `config.toml` (8).
- Search, ask, and eval accept `--k` overrides.
- `ask` prints the answer, then retrieved segments with pair IDs, segment positions, and task types.
- `agent` prints each tool call and result, then the answer.
- `--type` is one of: code, math, trivia, creative, roleplay, planning, other.

## Rerun the eval, RAG and agent

```sh
make report-eval    # print latest stored report; no model calls
make eval           # answer EVAL_200 with and without RAG, judge, print the report (~3 min)
make agent-demo     # the four demo questions with traces
```

- `make eval` overwrites today's run (`rag-<date>`). Keep several runs with `convo eval run --run-id NAME`.
- Quick test on 4 questions: `convo eval run --run-id smoke --limit 4`.

```sh
convo eval report                    # latest run, read from EVAL_RUNS (no Cortex calls)
convo eval report --run-id rag-structure-k8-v2-20261120 --markdown
convo eval judge                     # retry answers that got no score
```

- To change models, edit `[models]` in `config.toml`, then `make eval`.
- To change retrieval (chunk length, corpus), edit `sql/07_search_service.sql`, then `make build-search` and `make eval`.
- After a rerun, update the results in the README and `docs/reports/rag-eval.md`.

## Fine-tune on the Mac

The training data is already exported (2,700 train / 300 valid in `mlx/data/`). Training has not been run.

```sh
make curate         # optional: rebuild TRAIN_CODE_3K and re-export mlx/data/{train,valid}.jsonl
make train          # LoRA on Mistral 7B 4-bit: 2,400 iterations, batch 1 (mlx/lora_config.yaml)
make eval-local     # answer the 29 code eval questions with base and base + LoRA, judge, report
```

- `make train` writes the adapter to `mlx/adapters/` and the loss log to `mlx/logs/train-<time>.log`.
- A checkpoint is saved every 400 iterations, so you can stop early and still evaluate.
- Test run first: `make train-tiny` (40 examples, 40 iterations, adapter in `mlx/adapters/tiny`).
- Shorter run: `convo train --iters 800`.
- Batch 4 ran out of GPU memory, so the config uses batch 1 with gradient accumulation and checkpointing.
- Still out of memory: set `num_layers: 8`, then `max_seq_length: 1024` in `mlx/lora_config.yaml`.
- Another base model: `convo train --model mlx-community/OTHER --adapter mlx/adapters/other` (download it first).
- `make eval-local` stores variants `mlx_base` and `mlx_lora` in run `mlx-<date>`; reprint with `convo eval report --run-id mlx-<date>`.
- Other task types: `convo eval local --type TYPE --run-id NAME` (one type per run).
- The system prompt is folded into the first user message, because the Mistral chat template rejects a system role.

## Cost

```sh
make spend            # credits by service, last 7 days (lags a few hours)
make search-suspend   # pause CONVO_SEARCH when not demoing
make search-resume
```

- The Part 1 build showed about 1.2 warehouse credits; Cortex token charges were not yet visible in `ACCOUNT_USAGE` when this was written.
- The resource monitor `CONVO_RM` caps the warehouse only, not Cortex token charges.

## Tests

```sh
make test   # pure helpers only: SQL guard, reply parsing, chat export
```
