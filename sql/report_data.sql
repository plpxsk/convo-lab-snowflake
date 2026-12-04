-- Read-only data report refresh; no rebuilds or Cortex calls.
-- Run: make report-data
USE SCHEMA CONVO_DB.CORE;

-- session
SELECT CURRENT_TIMESTAMP(), CURRENT_WAREHOUSE(), CURRENT_DATABASE(), CURRENT_SCHEMA(), CURRENT_ROLE();

-- metadata
SELECT table_name, row_count, bytes, created, last_altered FROM information_schema.tables WHERE table_schema = 'CORE' AND table_type = 'BASE TABLE' ORDER BY table_name;

-- counts
SELECT 'RAW_CONVERSATIONS', COUNT(*) FROM RAW_CONVERSATIONS UNION ALL SELECT 'TURNS', COUNT(*) FROM TURNS UNION ALL SELECT 'QA_PAIRS', COUNT(*) FROM QA_PAIRS UNION ALL SELECT 'SAMPLE_50K', COUNT(*) FROM SAMPLE_50K UNION ALL SELECT 'CONV_TAGS', COUNT(*) FROM CONV_TAGS UNION ALL SELECT 'SEARCH_CORPUS', COUNT(*) FROM SEARCH_CORPUS UNION ALL SELECT 'TRAIN_CODE_3K', COUNT(*) FROM TRAIN_CODE_3K UNION ALL SELECT 'EVAL_RUNS', COUNT(*) FROM EVAL_RUNS;

-- turns
SELECT MEDIAN(n), AVG(n), MAX(n), COUNT_IF(n > 6), COUNT_IF(has_system > 0) FROM (SELECT conv_id, COUNT(*) n, COUNT_IF(role = 'system') has_system FROM TURNS GROUP BY conv_id);

-- lengths
SELECT AVG(LENGTH(question)), AVG(LENGTH(answer)), AVG(LENGTH(system_prompt)) FROM QA_PAIRS;

-- tags
SELECT task_type, COUNT(*), COUNT_IF(unsafe) FROM CONV_TAGS GROUP BY 1 ORDER BY 2 DESC;

-- languages
SELECT language, COUNT(*) FROM CONV_TAGS WHERE task_type = 'code' GROUP BY 1 ORDER BY 2 DESC LIMIT 10;

-- coverage
SELECT COUNT(*) FROM SAMPLE_50K s LEFT JOIN CONV_TAGS t ON s.conv_id = t.conv_id WHERE t.conv_id IS NULL;

-- eval
SELECT task_type, COUNT(*) FROM EVAL_200 GROUP BY 1 ORDER BY 1;

-- models
SELECT model, COUNT(*), MIN(tagged_at), MAX(tagged_at) FROM CONV_TAGS GROUP BY 1;
