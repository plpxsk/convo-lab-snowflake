"""A small agent that answers questions about the data with SQL and search.

Loop: the model sees the question, the tools and the schema, and replies with one
JSON tool call or a final answer. We run the tool, append the result, and repeat.
"""

import json
import re

from convo import cortex, db
from convo.search import search

MAX_STEPS = 4          # tool calls before the model must answer
MAX_ROWS = 50
SQL_TIMEOUT_SECONDS = 60
RESULT_CHARS = 4000    # cap on a tool result fed back to the model

# Tables the agent may query, with the notes it needs to use them correctly.
TABLES = {
    "TURNS": (
        "One row per turn, all 959k conversations. role is 'system', 'human' or 'gpt'. "
        "For a conversation's length in turns use GROUP BY conv_id HAVING COUNT(*) > N, not turn_idx "
        "(it starts at 0)."
    ),
    "QA_PAIRS": (
        "One row per human question with the gpt answer that follows, all conversations. "
        "Use it for question or answer text and lengths (LENGTH(answer)), joined to CONV_TAGS for the type."
    ),
    "CONV_TAGS": (
        "One row per conversation, only for the 50k tagged sample. task_type is one of code, math, "
        "trivia, creative, roleplay, planning, other. language is the programming language in "
        "lowercase (e.g. 'python') for code, else 'none'. Join on conv_id to filter by type."
    ),
    "EVAL_RUNS": (
        "Only for questions about evaluation results. Judge scores (1-5) per eval question and "
        "variant ('no_rag', 'rag', ...). Latest run: run_id = (SELECT run_id FROM EVAL_RUNS ORDER BY "
        "created_at DESC LIMIT 1). Compare variants per task_type in one query with "
        "AVG(IFF(variant = 'rag', score_correct, NULL)) - AVG(IFF(variant = 'no_rag', score_correct, NULL))."
    ),
}

PROMPT = """You answer questions about a dataset of AI chat conversations stored in Snowflake.

Tools:
- run_sql: {{"sql": "<one Snowflake SELECT>"}} -> rows (max {max_rows}). Read-only. Use it for counts, averages and comparisons.
- search_examples: {{"query": "<text>", "task_type": "<optional type>"}} -> similar question/answer pairs. Use it to find or show example conversations.
- describe_schema: {{}} -> the table and column list below.

Schema:
{schema}

Reply with exactly one JSON object and nothing else:
- to use a tool: {{"tool": "<name>", "args": {{...}}}}
- to finish: {{"final": "<short answer for the user, with the numbers or examples you found>"}}
You may use at most {max_steps} tool calls. Base the final answer only on tool results.

Question: {question}
"""


def describe_schema(cur) -> str:
    """Tables, columns and notes, read live from INFORMATION_SCHEMA."""
    names = ", ".join(f"'{t}'" for t in TABLES)
    rows = cur.execute(
        f"""
        SELECT table_name, LISTAGG(column_name || ' ' || data_type, ', ') WITHIN GROUP (ORDER BY ordinal_position)
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE table_schema = CURRENT_SCHEMA() AND table_name IN ({names})
        GROUP BY table_name ORDER BY table_name
        """
    ).fetchall()
    return "\n".join(f"- {table} ({columns})\n  {TABLES[table]}" for table, columns in rows)


def check_sql(sql: str) -> str:
    """Allow a single SELECT (or WITH ... SELECT) only. Returns the cleaned statement."""
    sql = sql.strip().rstrip(";").strip()
    if ";" in sql:
        raise ValueError("only one statement is allowed")
    if not re.match(r"(?is)^(select|with)\b", sql):
        raise ValueError("only SELECT statements are allowed")
    return sql


def run_sql(reader_cur, sql: str) -> str:
    """Run a checked SELECT under the read-only role, with a forced LIMIT."""
    sql = check_sql(sql)
    reader_cur.execute(f"SELECT * FROM (\n{sql}\n) LIMIT {MAX_ROWS}")
    columns = [d[0] for d in reader_cur.description]
    rows = [dict(zip(columns, row)) for row in reader_cur.fetchall()]
    return json.dumps(rows, default=str)


def search_examples(cur, query: str, task_type: str | None = None) -> str:
    hits = search(cur, query, task_type=task_type or None)
    return json.dumps([{"pair_id": h["pair_id"], "segment_idx": h["segment_idx"], "conv_id": h["conv_id"], "task_type": h["task_type"], "text": h["chunk"][:700]} for h in hits])


def parse_reply(reply: str) -> dict:
    """The model's JSON object, tolerating text or code fences around it."""
    match = re.search(r"\{.*\}", reply, re.DOTALL)
    if not match:
        raise ValueError("no JSON object in the reply")
    return json.loads(match.group(0), strict=False)   # models put raw newlines in strings


def run_tool(cur, reader_cur, call: dict) -> str:
    """Run one tool call. Errors go back to the model as text so it can correct itself."""
    tool, args = call.get("tool"), call.get("args") or {}
    try:
        if tool == "run_sql":
            return run_sql(reader_cur, args["sql"])
        if tool == "search_examples":
            return search_examples(cur, args["query"], args.get("task_type"))
        if tool == "describe_schema":
            return describe_schema(cur)
        return f"ERROR: unknown tool {tool!r}"
    except Exception as exc:  # noqa: BLE001 - shown to the model and kept in the trace
        return f"ERROR: {str(exc)[:500]}"


def answer(question: str, *, on_step=None) -> tuple[str, list[dict]]:
    """Run the loop. Returns (final answer, trace of tool calls and results)."""
    trace = []
    with db.connect() as conn, db.connect(read_only=True) as reader:
        cur, reader_cur = conn.cursor(), reader.cursor()
        reader_cur.execute(f"ALTER SESSION SET STATEMENT_TIMEOUT_IN_SECONDS = {SQL_TIMEOUT_SECONDS}")
        prompt = PROMPT.format(
            max_rows=MAX_ROWS, max_steps=MAX_STEPS, schema=describe_schema(cur), question=question
        )
        for step in range(MAX_STEPS + 1):
            if step == MAX_STEPS:
                prompt += '\nNo tool calls left. Reply with {"final": "..."} now.\n'
            reply = cortex.complete(cur, cortex.model("agent"), prompt, max_tokens=1500)
            try:
                call = parse_reply(reply)
            except ValueError as exc:   # includes json.JSONDecodeError
                if step == MAX_STEPS:
                    return reply.strip(), trace   # out of steps: show the raw reply
                call, result = {"invalid_reply": str(reply)[:300]}, f"ERROR: reply was not valid JSON ({exc})"
            else:
                if "final" in call:
                    return str(call["final"]), trace
                result = run_tool(cur, reader_cur, call)
            result = result[:RESULT_CHARS]
            trace.append({"call": call, "result": result})
            if on_step:
                on_step(trace[-1])
            prompt += f"\nYou: {json.dumps(call)}\nResult: {result}\n"
    return "No answer within the step limit.", trace
