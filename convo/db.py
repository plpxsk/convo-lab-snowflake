"""Snowflake connection as CONVO_APP (key-pair auth from .env)."""

import os

import snowflake.connector as sf

from convo.config import load_env, settings


def connect_kwargs() -> dict:
    load_env()
    env, sf_cfg = os.environ, settings()["snowflake"]
    kwargs = {
        "account": env["SNOWFLAKE_ACCOUNT"],
        "user": env["SNOWFLAKE_USER"],
        "role": env.get("SNOWFLAKE_ROLE", sf_cfg["role"]),
        "warehouse": env.get("SNOWFLAKE_WAREHOUSE", sf_cfg["warehouse"]),
        "database": env.get("SNOWFLAKE_DATABASE", sf_cfg["database"]),
        "schema": env.get("SNOWFLAKE_SCHEMA", sf_cfg["schema"]),
        # CLI runs are synchronous: always log out on close (also silences a FutureWarning).
        "enable_server_session_keep_alive_auto_detection": False,
    }
    if key_file := env.get("SNOWFLAKE_PRIVATE_KEY_FILE"):
        kwargs["authenticator"] = "SNOWFLAKE_JWT"
        kwargs["private_key_file"] = os.path.expanduser(key_file)
    else:
        kwargs["authenticator"] = env.get("SNOWFLAKE_AUTHENTICATOR", "snowflake")
        if kwargs["authenticator"] != "externalbrowser":
            kwargs["password"] = env["SNOWFLAKE_PASSWORD"]
    return kwargs


def connect(read_only: bool = False) -> sf.SnowflakeConnection:
    """Open a session as CONVO_APP.

    read_only=True switches to the SELECT-only reader role and turns off secondary
    roles; otherwise CONVO_ROLE's privileges would still allow DELETE/TRUNCATE.
    """
    conn = sf.connect(**connect_kwargs())
    if read_only:
        cur = conn.cursor()
        cur.execute(f"USE ROLE {settings()['snowflake']['reader_role']}")
        cur.execute("USE SECONDARY ROLES NONE")
    return conn
