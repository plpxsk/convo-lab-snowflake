"""Test Cortex Search end to end on 200 questions: `make test-search`.

Builds a throwaway service, runs one query, then drops it (search services bill while they exist).
"""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from convo import db  # noqa: E402

QUERY = "how do I reverse a linked list in Python"

with db.connect() as conn:
    cur = conn.cursor()
    try:
        cur.execute("""
            CREATE OR REPLACE TABLE SEARCH_PROBE CHANGE_TRACKING = TRUE AS
            SELECT r.id, LEFT(t.value:value::STRING, 1000) AS question
            FROM RAW_CONVERSATIONS r, LATERAL FLATTEN(r.conversations) t
            WHERE r.id LIKE '0000-0001%' AND t.value:from = 'human'
            QUALIFY ROW_NUMBER() OVER (PARTITION BY r.id ORDER BY t.index) = 1
            LIMIT 200
        """)
        start = time.time()
        cur.execute("""
            CREATE OR REPLACE CORTEX SEARCH SERVICE SEARCH_PROBE_SVC
              ON question ATTRIBUTES id
              WAREHOUSE = CONVO_WH TARGET_LAG = '1 day'
              AS SELECT id, question FROM SEARCH_PROBE
        """)
        print(f"service built in {time.time() - start:.0f}s")

        request = json.dumps({"query": QUERY, "columns": ["id", "question"], "limit": 3})
        raw = cur.execute(
            "SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('CONVO_DB.CORE.SEARCH_PROBE_SVC', %s)", (request,)
        ).fetchone()[0]
        print(f"query: {QUERY!r}")
        for hit in json.loads(raw)["results"]:
            print(f"  {hit['id']}  {hit['question'][:90]!r}")
    finally:
        cur.execute("DROP CORTEX SEARCH SERVICE IF EXISTS SEARCH_PROBE_SVC")
        cur.execute("DROP TABLE IF EXISTS SEARCH_PROBE")
        print("dropped probe service and table")
