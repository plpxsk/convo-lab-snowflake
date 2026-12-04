"""Query the CONVO_SEARCH Cortex Search service."""

import json

from convo.config import settings

COLUMNS = ["pair_id", "segment_idx", "conv_id", "task_type", "language", "chunk"]


def service_name() -> str:
    sf_cfg = settings()["snowflake"]
    return f"{sf_cfg['database']}.{sf_cfg['schema']}.CONVO_SEARCH"


def search(cur, query: str, *, task_type: str | None = None, k: int | None = None) -> list[dict]:
    """Top-k answer segments similar to `query`, optionally only one task type."""
    if k is None:
        k = settings()["retrieval"]["k"]
    request = {"query": query[:2000], "columns": COLUMNS, "limit": k}
    if task_type:
        request["filter"] = {"@eq": {"task_type": task_type}}
    raw = cur.execute(
        "SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW(%s, %s)", (service_name(), json.dumps(request))
    ).fetchone()[0]
    return json.loads(raw)["results"]
