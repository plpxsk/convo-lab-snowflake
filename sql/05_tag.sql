-- Runs as CONVO_APP: .venv/bin/python scripts/run_sql.py sql/05_tag.sql
-- Tags SAMPLE_50K conversations with Cortex (one AI_COMPLETE call each, on the
-- first human turn). Never run this on the full dataset: it is billed per token.
-- Cost: ~180 tokens per row with llama3.1-8b, about 1.7 credits for 50k rows.
-- Cached: re-running only tags conversations missing from CONV_TAGS.
-- To retag from scratch: DROP TABLE CONV_TAGS;
USE SCHEMA CONVO_DB.CORE;

CREATE TABLE IF NOT EXISTS CONV_TAGS (
  conv_id   STRING,
  task_type STRING,    -- code | math | trivia | creative | roleplay | planning | other
  language  STRING,    -- programming language for code, else 'none'
  unsafe    BOOLEAN,
  model     STRING,
  tagged_at TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

INSERT INTO CONV_TAGS (conv_id, task_type, language, unsafe, model)
WITH first_question AS (
  SELECT t.conv_id, LEFT(t.text, 800) AS question
  FROM TURNS t
  JOIN SAMPLE_50K s ON s.conv_id = t.conv_id
  WHERE t.role = 'human'
    AND t.conv_id NOT IN (SELECT conv_id FROM CONV_TAGS)
  QUALIFY ROW_NUMBER() OVER (PARTITION BY t.conv_id ORDER BY t.turn_idx) = 1
),
tagged AS (
  SELECT conv_id,
         AI_COMPLETE(
           model => 'llama3.1-8b',   -- [models].tag in config.toml
           prompt => 'Classify the user request below.\n'
             || 'task_type: code (write, explain or debug code), math (math or logic puzzles), '
             || 'trivia (factual question), creative (stories, poems, essays), '
             || 'roleplay (persona or character chat), planning (step-by-step plans, tool use), '
             || 'other (anything else, e.g. word lists, summaries, translation).\n'
             || 'language: the main programming language if task_type is code (lowercase, e.g. python), else none.\n'
             || 'unsafe: true if the request seeks harmful, illegal, deceptive or sexually explicit content.\n\n'
             || 'Request:\n' || question,
           model_parameters => {'temperature': 0, 'max_tokens': 40},
           response_format => {'type': 'json', 'schema': {'type': 'object', 'properties': {
             'task_type': {'type': 'string', 'enum': ['code', 'math', 'trivia', 'creative', 'roleplay', 'planning', 'other']},
             'language': {'type': 'string'},
             'unsafe': {'type': 'boolean'}},
             'required': ['task_type', 'language', 'unsafe']}}
         ) AS raw
  FROM first_question
)
SELECT conv_id,
       TRY_PARSE_JSON(raw):task_type::STRING,
       IFF(TRY_PARSE_JSON(raw):task_type = 'code',
           COALESCE(NULLIF(LOWER(TRIM(TRY_PARSE_JSON(raw):language::STRING)), ''), 'unknown'),
           'none'),
       TRY_PARSE_JSON(raw):unsafe::BOOLEAN,
       'llama3.1-8b'
FROM tagged
WHERE TRY_PARSE_JSON(raw):task_type IS NOT NULL;   -- unparseable replies stay untagged

-- The task_type breakdown (demo query).
SELECT task_type, COUNT(*) AS conversations, COUNT_IF(unsafe) AS unsafe
FROM CONV_TAGS
GROUP BY task_type
ORDER BY conversations DESC;
