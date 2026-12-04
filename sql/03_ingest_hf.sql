-- Runs as CONVO_APP: .venv/bin/python scripts/run_sql.py sql/03_ingest_hf.sql
-- Loads a Hugging Face dataset into RAW_CONVERSATIONS entirely inside Snowflake:
-- the procedure streams each Parquet file to @RAW_STAGE/hf/, then COPY INTO.
-- Needs sql/01_setup.sql and sql/02_hf_access.sql first. Re-running replaces the rows.
USE SCHEMA CONVO_DB.CORE;

CREATE OR REPLACE PROCEDURE INGEST_HF(DATASET_ID STRING, MAX_FILES INT)
  RETURNS STRING
  LANGUAGE PYTHON
  RUNTIME_VERSION = '3.12'
  PACKAGES = ('snowflake-snowpark-python', 'requests')
  EXTERNAL_ACCESS_INTEGRATIONS = (HF_ACCESS)
  HANDLER = 'run'
  EXECUTE AS OWNER
AS
$$
import os
import tempfile

import requests

STAGE = "@RAW_STAGE/hf/"


def run(session, dataset_id, max_files):
    api = f"https://huggingface.co/api/datasets/{dataset_id}/parquet/default/train"
    urls = requests.get(api, timeout=60).json()
    if max_files:
        urls = urls[:max_files]

    session.sql(f"REMOVE {STAGE}").collect()
    tmp = tempfile.mkdtemp()
    for i, url in enumerate(urls):
        path = os.path.join(tmp, f"part-{i:05d}.parquet")
        with requests.get(url, stream=True, timeout=900) as r:
            r.raise_for_status()
            with open(path, "wb") as f:
                for chunk in r.iter_content(chunk_size=8 << 20):
                    f.write(chunk)
        session.file.put(path, STAGE, auto_compress=False, overwrite=True)
        os.remove(path)

    session.sql("TRUNCATE TABLE RAW_CONVERSATIONS").collect()
    session.sql(f"""
        COPY INTO RAW_CONVERSATIONS (id, conversations)
        FROM (
            SELECT REPLACE(METADATA$FILENAME, 'hf/', '') || ':' || METADATA$FILE_ROW_NUMBER,
                   $1:conversations
            FROM {STAGE}
        )
        FILE_FORMAT = (TYPE = PARQUET)
        PATTERN = '.*part-.*[.]parquet'
        FORCE = TRUE
    """).collect()
    n = session.sql("SELECT COUNT(*) FROM RAW_CONVERSATIONS").collect()[0][0]
    return f"{len(urls)} parquet files from {dataset_id}; RAW_CONVERSATIONS has {n:,} rows"
$$;

-- 0 = all files (4 files, ~235 MB each, ~959k rows). Use 1 for a quicker first test.
CALL INGEST_HF('NousResearch/Hermes-3-Dataset', 0);
