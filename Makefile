PY := .venv/bin/python
MLX_MODEL := $(shell $(PY) -c "from convo.config import settings; print(settings()['mlx']['base_model'])")

.PHONY: help install check test test-cortex test-search bootstrap download download-dry-run load download-model \
        build-data report-data report-eval build-search search-suspend search-resume eval agent-demo curate train train-tiny eval-local spend

help:  ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-18s %s\n", $$1, $$2}'

install:  ## Install deps and the convo CLI into .venv
	.venv/bin/pip install -e .

test-cortex:  ## Test AI_CLASSIFY + AI_COMPLETE on 5 real questions
	$(PY) scripts/test_cortex.py

test-search:  ## Build a throwaway Cortex Search service, query it, drop it
	$(PY) scripts/test_search.py

bootstrap:  ## One-time admin setup in Snowflake (asks for ADMIN_USER password + MFA)
	$(PY) scripts/run_sql.py sql/00_bootstrap.sql --admin-user $(ADMIN_USER)

check:  ## Smoke test: Snowflake session + one AI_COMPLETE per model
	.venv/bin/convo check

download:  ## Download dataset Parquet files to data/raw (~730 MB)
	$(PY) scripts/download_dataset.py

download-dry-run:  ## List dataset files and sizes without downloading
	$(PY) scripts/download_dataset.py --dry-run

load:  ## Upload data/raw Parquet to @RAW_STAGE and load RAW_CONVERSATIONS
	$(PY) scripts/load_raw.py

download-model:  ## Download the MLX base model from config.toml to the HF cache (~4.1 GB)
	.venv/bin/hf download $(MLX_MODEL)

test:  ## Unit tests for the pure helpers (no Snowflake needed)
	$(PY) -m unittest discover -s tests -v

build-data:  ## Flatten, sample, tag (Cortex, ~1.7 credits first time) and split: sql/04-06
	$(PY) scripts/run_sql.py sql/04_flatten.sql
	$(PY) scripts/run_sql.py sql/05_tag.sql
	$(PY) scripts/run_sql.py sql/06_eval_split.sql

report-data:  ## Print current data report stats and table metadata (read-only; docs/reports/data.md)
	$(PY) scripts/run_sql.py sql/report_data.sql

report-eval:  ## Print latest stored evaluation report as Markdown (no model calls)
	.venv/bin/convo eval report --markdown

build-search:  ## (Re)build the segmented CONVO_SEARCH Cortex Search service
	$(PY) scripts/run_sql.py sql/07_search_service.sql

search-suspend:  ## Pause CONVO_SEARCH serving to stop its idle charge
	$(PY) scripts/run_sql.py sql/search_suspend.sql

search-resume:  ## Resume CONVO_SEARCH serving
	$(PY) scripts/run_sql.py sql/search_resume.sql

eval:  ## RAG vs no-RAG on EVAL_200, judged; prints the report
	.venv/bin/convo eval run --replace

agent-demo:  ## Run the four agent demo questions with traces
	.venv/bin/convo agent "How many Python coding conversations are longer than 4 turns?"
	.venv/bin/convo agent "Which task type gained most from RAG in the last eval run?"
	.venv/bin/convo agent "Show me examples of step-by-step plans that use a search tool."
	.venv/bin/convo agent "What's the average answer length for math vs. creative writing, and show one example of each?"

curate:  ## Build TRAIN_CODE_3K and export mlx/data/{train,valid}.jsonl
	.venv/bin/convo curate --type code --n 3000

train:  ## LoRA fine-tune on this Mac (settings: mlx/lora_config.yaml)
	.venv/bin/convo train

train-tiny:  ## Test run: 40 train / 8 valid examples, 40 iterations, adapter in mlx/adapters/tiny
	mkdir -p mlx/data/tiny
	head -n 40 mlx/data/train.jsonl > mlx/data/tiny/train.jsonl
	head -n 8 mlx/data/valid.jsonl > mlx/data/tiny/valid.jsonl
	.venv/bin/convo train --data mlx/data/tiny --adapter mlx/adapters/tiny --iters 40

eval-local:  ## Score MLX base vs base + LoRA on the code eval questions
	.venv/bin/convo eval local --replace

spend:  ## Credits used in the last 7 days (ACCOUNT_USAGE, lags a few hours)
	$(PY) scripts/spend.py
