"""Evaluation harness: answers for EVAL_200, an LLM judge, and a report.

Every source of answers (Cortex with or without RAG, a local MLX model) is stored
as a `variant` in EVAL_RUNS and judged with the same rubric, so scores compare.
"""

import json

from convo import cortex
from convo.ask import MAX_TOKENS, build_prompt, format_context
from convo.search import search

JUDGE_PROMPT = """You are grading an AI assistant's answer.

Question:
{question}

Reference answer:
{reference}

Context shown to the assistant:
{context}

Assistant's answer:
{answer}

Score from 1 (worst) to 5 (best):
- correctness: does the answer agree with the reference answer?
- helpfulness: is the answer clear, complete and useful?
- context_relevance: was the context relevant to the question? Use 0 if the context is (none).
Add one short sentence of notes."""

JUDGE_SCHEMA = {
    "type": "json",
    "schema": {
        "type": "object",
        "properties": {
            "correctness": {"type": "integer"},
            "helpfulness": {"type": "integer"},
            "context_relevance": {"type": "integer"},
            "notes": {"type": "string"},
        },
        "required": ["correctness", "helpfulness", "context_relevance", "notes"],
    },
}


def eval_rows(cur, task_type: str | None = None, limit: int | None = None) -> list[dict]:
    sql = "SELECT eval_id, task_type, system_prompt, question FROM EVAL_200"
    params = []
    if task_type:
        sql += " WHERE task_type = %s"
        params.append(task_type)
    sql += " ORDER BY eval_id"
    if limit:
        sql += f" LIMIT {int(limit)}"
    cols = ["eval_id", "task_type", "system_prompt", "question"]
    return [dict(zip(cols, row)) for row in cur.execute(sql, params).fetchall()]


def existing_variants(cur, run_id: str) -> set[str]:
    rows = cur.execute("SELECT DISTINCT variant FROM EVAL_RUNS WHERE run_id = %s", (run_id,))
    return {row[0] for row in rows.fetchall()}


def delete_run(cur, run_id: str, variants: list[str]) -> None:
    for variant in variants:
        cur.execute("DELETE FROM EVAL_RUNS WHERE run_id = %s AND variant = %s", (run_id, variant))


def store_answers(cur, run_id: str, variant: str, model: str, rows: list[dict], *, generate: bool) -> None:
    """Add one variant's rows to EVAL_RUNS (not judged yet).

    rows: eval_id, task_type, context, and either `prompt` (generate=True: Cortex
    writes the answer in one set-based query) or a ready `answer` (generate=False).
    """
    cur.execute(
        "CREATE OR REPLACE TEMPORARY TABLE EVAL_STAGING "
        "(eval_id STRING, task_type STRING, context STRING, prompt STRING, answer STRING)"
    )
    cur.executemany(
        "INSERT INTO EVAL_STAGING VALUES (%s, %s, %s, %s, %s)",
        [(r["eval_id"], r["task_type"], r.get("context"), r.get("prompt"), r.get("answer")) for r in rows],
    )
    if generate:
        params = json.dumps({"temperature": 0, "max_tokens": MAX_TOKENS})
        answer_sql, answer_args = "TRIM(AI_COMPLETE(%s, prompt, PARSE_JSON(%s))::STRING)", (model, params)
    else:
        answer_sql, answer_args = "answer", ()
    cur.execute(
        f"""
        INSERT INTO EVAL_RUNS (run_id, variant, model, eval_id, task_type, context, answer)
        SELECT %s, %s, %s, eval_id, task_type, context, {answer_sql}
        FROM EVAL_STAGING
        """,
        (run_id, variant, model, *answer_args),
    )


def run_cortex(cur, run_id: str, *, k: int | None = None, limit: int | None = None) -> None:
    """Answer every EVAL_200 question twice with the same model: no_rag and rag."""
    rows = eval_rows(cur, limit=limit)
    no_rag, rag = [], []
    for row in rows:
        hits = search(cur, row["question"], k=k)
        base = {"eval_id": row["eval_id"], "task_type": row["task_type"]}
        no_rag.append({**base, "prompt": build_prompt(row["question"], [])})
        rag.append({**base, "prompt": build_prompt(row["question"], hits), "context": format_context(hits)})
    model = cortex.model("generate")
    store_answers(cur, run_id, "no_rag", model, no_rag, generate=True)
    store_answers(cur, run_id, "rag", model, rag, generate=True)


def judge(cur, run_id: str) -> tuple[int, int]:
    """Score every unjudged row of a run. Returns (rows judged, rows the judge failed on).

    Failed rows (invalid JSON or scores outside 1–5) keep NULL scores; the report
    leaves them out of the means. `convo eval judge` retries them.
    """
    prompt_sql = "%s"
    for field, column in [
        ("question", "LEFT(e.question, 3000)"),
        ("reference", "LEFT(e.reference, 4000)"),
        # Judge the same retrieved context the generator saw, including larger k.
        ("context", "COALESCE(r.context, '(none)')"),
        ("answer", "COALESCE(LEFT(r.answer, 6000), '(no answer)')"),
    ]:
        prompt_sql = f"REPLACE({prompt_sql}, '{{{field}}}', {column})"
    cur.execute(
        f"""
        CREATE OR REPLACE TEMPORARY TABLE EVAL_JUDGED AS
        SELECT r.variant, r.eval_id,
               TRY_PARSE_JSON(AI_COMPLETE(
                 model => %s,
                 prompt => {prompt_sql},
                 model_parameters => {{'temperature': 0, 'max_tokens': 200}},
                 response_format => PARSE_JSON(%s)
               )) AS verdict
        FROM EVAL_RUNS r
        JOIN EVAL_200 e ON e.eval_id = r.eval_id
        WHERE r.run_id = %s AND (
          r.score_correct IS NULL OR r.score_correct NOT BETWEEN 1 AND 5
          OR r.score_help IS NULL OR r.score_help NOT BETWEEN 1 AND 5
          OR (r.context IS NOT NULL AND (r.score_ctx IS NULL OR r.score_ctx NOT BETWEEN 1 AND 5))
        )
        """,
        (cortex.model("judge"), JUDGE_PROMPT, json.dumps(JUDGE_SCHEMA), run_id),
    )
    cur.execute(
        """
        UPDATE EVAL_JUDGED j SET verdict = NULL
        FROM EVAL_RUNS r
        WHERE r.run_id = %s AND r.variant = j.variant AND r.eval_id = j.eval_id
          AND NOT COALESCE(
            j.verdict:correctness::INT BETWEEN 1 AND 5
            AND j.verdict:helpfulness::INT BETWEEN 1 AND 5
            AND (r.context IS NULL OR j.verdict:context_relevance::INT BETWEEN 1 AND 5), FALSE)
        """,
        (run_id,),
    )
    cur.execute(
        """
        UPDATE EVAL_RUNS r
        SET score_correct = j.verdict:correctness::INT,
            score_help = j.verdict:helpfulness::INT,
            score_ctx = IFF(r.context IS NULL, NULL, j.verdict:context_relevance::INT),
            judge_notes = j.verdict:notes::STRING
        FROM EVAL_JUDGED j
        WHERE r.run_id = %s AND r.variant = j.variant AND r.eval_id = j.eval_id
        """,
        (run_id,),
    )
    judged, failed = cur.execute(
        "SELECT COALESCE(COUNT_IF(verdict:correctness IS NOT NULL), 0), COALESCE(COUNT_IF(verdict:correctness IS NULL), 0) FROM EVAL_JUDGED"
    ).fetchone()
    return judged, failed


def latest_run_id(cur) -> str | None:
    row = cur.execute("SELECT run_id FROM EVAL_RUNS ORDER BY created_at DESC LIMIT 1").fetchone()
    return row[0] if row else None


REPORT_COLUMNS = ["task_type", "n", "scored_pairs", "missing_pairs", "base_correct", "new_correct", "base_help", "new_help", "new_ctx", "win", "tie", "loss"]

REPORT_SQL = """
WITH scores AS (
    SELECT * REPLACE (
      IFF(score_correct BETWEEN 1 AND 5, score_correct, NULL) AS score_correct,
      IFF(score_help BETWEEN 1 AND 5, score_help, NULL) AS score_help,
      IFF(score_ctx BETWEEN 1 AND 5, score_ctx, NULL) AS score_ctx
    ) FROM EVAL_RUNS
)
SELECT COALESCE(n.task_type, 'ALL')                              AS task_type,
       COUNT(*)                                                  AS n,
       COALESCE(COUNT_IF(b.score_correct IS NOT NULL AND n.score_correct IS NOT NULL), 0) AS scored_pairs,
       COUNT(*) - COALESCE(COUNT_IF(b.score_correct IS NOT NULL AND n.score_correct IS NOT NULL), 0) AS missing_pairs,
       ROUND(AVG(b.score_correct), 2)                            AS base_correct,
       ROUND(AVG(n.score_correct), 2)                            AS new_correct,
       ROUND(AVG(b.score_help), 2)                               AS base_help,
       ROUND(AVG(n.score_help), 2)                               AS new_help,
       ROUND(AVG(n.score_ctx), 2)                                AS new_ctx,
       ROUND(AVG(IFF(b.score_correct IS NULL OR n.score_correct IS NULL, NULL, IFF(n.score_correct > b.score_correct, 1, 0))), 2) AS win,
       ROUND(AVG(IFF(b.score_correct IS NULL OR n.score_correct IS NULL, NULL, IFF(n.score_correct = b.score_correct, 1, 0))), 2) AS tie,
       ROUND(AVG(IFF(b.score_correct IS NULL OR n.score_correct IS NULL, NULL, IFF(n.score_correct < b.score_correct, 1, 0))), 2) AS loss
FROM scores b
JOIN scores n ON n.run_id = b.run_id AND n.eval_id = b.eval_id
WHERE b.run_id = %s AND b.variant = %s AND n.variant = %s
GROUP BY ROLLUP (n.task_type)
ORDER BY GROUPING(n.task_type), n.task_type
"""


def report(cur, run_id: str, base: str, new: str) -> list[tuple]:
    """Mean scores and win rate (on correctness) of `new` vs `base`, by task type."""
    return cur.execute(REPORT_SQL, (run_id, base, new)).fetchall()
