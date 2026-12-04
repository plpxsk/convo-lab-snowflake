"""Test Cortex AI functions on 5 real questions: `make test-cortex`.

AI_CLASSIFY for task type, then one AI_COMPLETE each with the tag and generate models.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from convo import cortex, db  # noqa: E402

TASK_TYPES = ["code", "math", "trivia", "creative", "roleplay", "planning", "other"]
LABELS_SQL = "[" + ", ".join(f"'{t}'" for t in TASK_TYPES) + "]"  # fixed list, safe to inline

FIRST_QUESTIONS = """
    SELECT r.id, LEFT(t.value:value::STRING, 300) AS question
    FROM RAW_CONVERSATIONS r, LATERAL FLATTEN(r.conversations) t
    WHERE r.id LIKE '0003-00000%' AND t.value:from = 'human'
    QUALIFY ROW_NUMBER() OVER (PARTITION BY r.id ORDER BY t.index) = 1
    ORDER BY r.id
    LIMIT 5
"""

with db.connect() as conn:
    cur = conn.cursor()
    rows = cur.execute(f"""
        SELECT id, question, AI_CLASSIFY(question, {LABELS_SQL}):labels[0]::STRING AS task_type
        FROM ({FIRST_QUESTIONS})
    """).fetchall()
    print("AI_CLASSIFY:")
    for id_, question, task_type in rows:
        print(f"  {id_}  {task_type:9} {question[:70]!r}")

    question = rows[0][1]
    for role in ("tag", "generate"):
        prompt = f"Answer in one short sentence.\n\n{question}"
        reply = cortex.complete(cur, cortex.model(role), prompt, max_tokens=60)
        print(f"AI_COMPLETE {role} ({cortex.model(role)}): {reply.strip()[:150]!r}")
