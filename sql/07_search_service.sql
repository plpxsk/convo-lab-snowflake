-- Runs as CONVO_APP: .venv/bin/python scripts/run_sql.py sql/07_search_service.sql
-- Cortex Search over the tagged sample: SAMPLE_50K pairs, minus EVAL_200, minus unsafe.
-- Cost: embedding depends on corpus size, then a small
-- serving charge while the service exists. Pause it with `make search-suspend`.
USE SCHEMA CONVO_DB.CORE;

-- Keep paragraphs and fenced code blocks together when they fit the budget.
-- Oversized blocks fall back to line/word boundaries; no text is discarded.
CREATE OR REPLACE FUNCTION ANSWER_SEGMENTS(answer STRING)
RETURNS ARRAY
LANGUAGE PYTHON
RUNTIME_VERSION = '3.11'
HANDLER = 'split_answer'
AS $$
-- include: ../convo/chunk.py
$$;

CREATE OR REPLACE TABLE SEARCH_CORPUS CHANGE_TRACKING = TRUE AS
SELECT p.pair_id,
       p.conv_id,
       segment.index::INT AS segment_idx,
       g.task_type,
       g.language,
       'Question: ' || p.question || '\nAnswer: ' || segment.value::STRING AS chunk
FROM QA_PAIRS p
JOIN CONV_TAGS g ON g.conv_id = p.conv_id,
LATERAL FLATTEN(ANSWER_SEGMENTS(p.answer)) segment
WHERE NOT g.unsafe
  AND p.conv_id NOT IN (SELECT eval_id FROM EVAL_200);

CREATE OR REPLACE CORTEX SEARCH SERVICE CONVO_SEARCH
  ON chunk
  ATTRIBUTES task_type, language
  WAREHOUSE = CONVO_WH
  TARGET_LAG = '1 day'
  AS SELECT pair_id, conv_id, segment_idx, task_type, language, chunk FROM SEARCH_CORPUS;

SELECT COUNT(*) AS indexed_pairs FROM SEARCH_CORPUS;
