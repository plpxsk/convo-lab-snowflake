-- Runs as CONVO_APP: .venv/bin/python scripts/run_sql.py sql/04_flatten.sql
-- Full-dataset tables, plain SQL (warehouse cost only, no Cortex calls).
-- Needs RAW_CONVERSATIONS (make load). Re-running rebuilds all three tables.
USE SCHEMA CONVO_DB.CORE;

-- One row per turn.
CREATE OR REPLACE TABLE TURNS AS
SELECT r.id                        AS conv_id,
       t.index::INT                AS turn_idx,
       t.value:from::STRING        AS role,      -- system | human | gpt
       t.value:value::STRING       AS text,
       LENGTH(t.value:value::STRING) AS n_chars
FROM RAW_CONVERSATIONS r, LATERAL FLATTEN(r.conversations) t;

-- One row per human turn, joined to the gpt turn that follows it.
CREATE OR REPLACE TABLE QA_PAIRS AS
SELECT h.conv_id,
       h.turn_idx                  AS pair_idx,
       h.conv_id || ':' || h.turn_idx AS pair_id,
       s.text                      AS system_prompt,
       h.text                      AS question,
       g.text                      AS answer
FROM TURNS h
JOIN TURNS g
  ON g.conv_id = h.conv_id AND g.turn_idx = h.turn_idx + 1 AND g.role = 'gpt'
LEFT JOIN TURNS s
  ON s.conv_id = h.conv_id AND s.turn_idx = 0 AND s.role = 'system'
WHERE h.role = 'human';

-- 50k conversation IDs, fixed by a seeded hash (SAMPLE ... SEED does not
-- support fixed-size row counts). The only rows that get Cortex calls.
CREATE OR REPLACE TABLE SAMPLE_50K AS
SELECT id AS conv_id
FROM RAW_CONVERSATIONS
ORDER BY HASH(id, 42)
LIMIT 50000;

SELECT 'RAW_CONVERSATIONS' AS table_name, COUNT(*) AS n FROM RAW_CONVERSATIONS
UNION ALL SELECT 'TURNS', COUNT(*) FROM TURNS
UNION ALL SELECT 'QA_PAIRS', COUNT(*) FROM QA_PAIRS
UNION ALL SELECT 'SAMPLE_50K', COUNT(*) FROM SAMPLE_50K;
