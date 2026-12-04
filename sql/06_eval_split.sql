-- Runs as CONVO_APP: .venv/bin/python scripts/run_sql.py sql/06_eval_split.sql
-- EVAL_200: 200 held-out single-turn questions, spread evenly over task types.
-- Never indexed for search and never trained on. Deterministic: same rows every run.
-- EVAL_RUNS: answers and judge scores from every variant (kept across re-runs).
USE SCHEMA CONVO_DB.CORE;

CREATE OR REPLACE TABLE EVAL_200 AS
WITH single_turn AS (
  SELECT conv_id FROM QA_PAIRS
  WHERE conv_id IN (SELECT conv_id FROM SAMPLE_50K)
  GROUP BY conv_id HAVING COUNT(*) = 1
),
candidates AS (
  SELECT p.conv_id       AS eval_id,
         g.task_type,
         g.language,
         p.system_prompt,
         p.question,
         p.answer        AS reference,
         ROW_NUMBER() OVER (PARTITION BY g.task_type ORDER BY HASH(p.conv_id, 42)) AS rank_in_type
  FROM QA_PAIRS p
  JOIN single_turn s ON s.conv_id = p.conv_id
  JOIN CONV_TAGS g ON g.conv_id = p.conv_id
  WHERE NOT g.unsafe
    AND LENGTH(p.question) BETWEEN 20 AND 2000
    AND LENGTH(p.answer) BETWEEN 20 AND 4000
)
-- round-robin over task types: 1st of each type, then 2nd of each, ...
SELECT * EXCLUDE rank_in_type
FROM candidates
ORDER BY rank_in_type, task_type
LIMIT 200;

CREATE TABLE IF NOT EXISTS EVAL_RUNS (
  run_id        STRING,
  variant       STRING,   -- no_rag | rag | mlx_base | mlx_lora | ...
  model         STRING,
  eval_id       STRING,
  task_type     STRING,
  answer        STRING,
  context       STRING,   -- retrieved examples shown to the model (RAG only)
  score_correct INT,      -- 1-5 vs the reference answer
  score_help    INT,      -- 1-5 helpfulness
  score_ctx     INT,      -- 1-5 context relevance (RAG only)
  judge_notes   STRING,
  created_at    TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

SELECT task_type, COUNT(*) AS n FROM EVAL_200 GROUP BY task_type ORDER BY task_type;
