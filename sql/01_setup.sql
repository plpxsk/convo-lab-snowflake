-- Runs as CONVO_APP: .venv/bin/python scripts/run_sql.py sql/01_setup.sql
-- Landing zone for the dataset. Warehouse, database, role: see 00_bootstrap.sql.
USE SCHEMA CONVO_DB.CORE;

CREATE FILE FORMAT IF NOT EXISTS NDJSON_FMT
  TYPE = JSON STRIP_OUTER_ARRAY = FALSE COMPRESSION = AUTO;

CREATE STAGE IF NOT EXISTS RAW_STAGE FILE_FORMAT = NDJSON_FMT;

CREATE TABLE IF NOT EXISTS RAW_CONVERSATIONS (
  id            STRING,
  conversations VARIANT,
  loaded_at     TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);
