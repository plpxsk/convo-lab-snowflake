"""Thin wrapper over Snowflake AI_COMPLETE."""

import json

from convo.config import settings


def model(role: str) -> str:
    """Model name for a role in config.toml [models]: generate, tag or judge."""
    return settings()["models"][role]


def complete(cur, model: str, prompt: str, *, max_tokens: int = 512, temperature: float = 0.0) -> str:
    params = json.dumps({"max_tokens": max_tokens, "temperature": temperature})
    out = cur.execute(
        "select ai_complete(%s, %s, parse_json(%s))", (model, prompt, params)
    ).fetchone()[0]
    try:  # with model parameters, AI_COMPLETE returns a JSON-encoded string
        decoded = json.loads(out)
    except json.JSONDecodeError:
        return out
    return decoded if isinstance(decoded, str) else out
