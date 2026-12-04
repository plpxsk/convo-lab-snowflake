"""Curate a training slice in Snowflake and export it as MLX chat JSONL."""

import json
from pathlib import Path

from convo.config import ROOT

TASK_TYPES = ["code", "math", "trivia", "creative", "roleplay", "planning", "other"]
DATA_DIR = ROOT / "mlx" / "data"
MAX_CHARS = 6000        # about 2,048 tokens at ~3 characters per token (code is token-dense)
MIN_ANSWER_CHARS = 50   # drop near-empty answers
VALID_SHARE = 0.1

ROLES = {"human": "user", "gpt": "assistant"}


def table_name(task_type: str, n: int) -> str:
    """code, 3000 -> TRAIN_CODE_3K."""
    if task_type not in TASK_TYPES:
        raise ValueError(f"task_type must be one of {TASK_TYPES}")
    return f"TRAIN_{task_type.upper()}_{round(n / 1000)}K"


def build_table(cur, task_type: str, n: int) -> str:
    """Create the training table: safe, short, deduplicated, balanced by language."""
    table = table_name(task_type, n)
    language_cap = n // 2   # no single language is more than half the set
    cur.execute(
        f"""
        CREATE OR REPLACE TABLE {table} AS
        WITH stats AS (
          SELECT conv_id,
                 COUNT(*)                                      AS n_turns,
                 SUM(n_chars)                                  AS total_chars,
                 MIN(IFF(role = 'gpt', n_chars, NULL))         AS shortest_answer,
                 HASH(MIN_BY(text, IFF(role = 'human', turn_idx, NULL))) AS first_question_hash
          FROM TURNS
          WHERE conv_id IN (SELECT conv_id FROM SAMPLE_50K)
          GROUP BY conv_id
        )
        SELECT s.conv_id, g.language, s.n_turns, s.total_chars
        FROM stats s
        JOIN CONV_TAGS g ON g.conv_id = s.conv_id
        WHERE g.task_type = %s
          AND NOT g.unsafe
          AND s.n_turns BETWEEN 2 AND 6
          AND s.total_chars <= {MAX_CHARS}
          AND s.shortest_answer >= {MIN_ANSWER_CHARS}
          AND s.conv_id NOT IN (SELECT eval_id FROM EVAL_200)
        QUALIFY ROW_NUMBER() OVER (PARTITION BY s.first_question_hash ORDER BY s.conv_id) = 1
            AND ROW_NUMBER() OVER (PARTITION BY g.language ORDER BY HASH(s.conv_id, 42)) <= {language_cap}
        ORDER BY HASH(s.conv_id, 42)
        LIMIT {int(n)}
        """,
        (task_type,),
    )
    return table


def to_messages(turns: list[dict]) -> list[dict]:
    """Dataset turns ({from, value}) -> chat messages ({role, content}).

    The system prompt is folded into the first user message: the Mistral chat
    template only accepts alternating user/assistant turns.
    """
    system = ""
    messages = []
    for turn in turns:
        if turn["from"] == "system":
            system = turn["value"].strip() + "\n\n"
            continue
        content = turn["value"]
        if system and turn["from"] == "human":
            content, system = system + content, ""
        messages.append({"role": ROLES[turn["from"]], "content": content})
    return messages


def export_jsonl(cur, table: str, out_dir: Path = DATA_DIR) -> dict[str, int]:
    """Write train.jsonl and valid.jsonl (about 90/10) for mlx_lm.lora."""
    rows = cur.execute(
        f"""
        SELECT r.conversations
        FROM {table} t JOIN RAW_CONVERSATIONS r ON r.id = t.conv_id
        ORDER BY HASH(t.conv_id, 42)
        """
    ).fetchall()
    examples = [{"messages": to_messages(json.loads(row[0]))} for row in rows]
    n_valid = round(len(examples) * VALID_SHARE)
    splits = {"valid": examples[:n_valid], "train": examples[n_valid:]}
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, split in splits.items():
        with open(out_dir / f"{name}.jsonl", "w") as f:
            for example in split:
                f.write(json.dumps(example, ensure_ascii=False) + "\n")
    return {name: len(split) for name, split in splits.items()}
