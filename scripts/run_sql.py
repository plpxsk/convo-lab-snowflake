"""Run a .sql file against Snowflake, statement by statement.

As the app user (key pair from .env):
    .venv/bin/python scripts/run_sql.py sql/01_setup.sql

As an admin (prompts for password and MFA code; nothing is stored):
    .venv/bin/python scripts/run_sql.py sql/00_bootstrap.sql --admin-user YOUR_LOGIN
"""

import getpass
import io
import os
import sys
from pathlib import Path

import snowflake.connector as sf
import typer
from snowflake.connector.util_text import split_statements

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from convo.config import load_env  # noqa: E402
from convo.db import connect_kwargs  # noqa: E402

def read_sql(path: Path) -> str:
    lines = []
    for line in path.read_text().splitlines(keepends=True):
        if line.startswith("-- include: "):
            lines.append((path.parent / line.removeprefix("-- include: ").strip()).read_text())
        else:
            lines.append(line)
    return "".join(lines)


app = typer.Typer(add_completion=False)


@app.command()
def main(
    sql_file: Path = typer.Argument(..., exists=True, dir_okay=False),
    admin_user: str = typer.Option(None, help="Log in as this user with password + MFA."),
    admin_role: str = typer.Option("ACCOUNTADMIN"),
) -> None:
    load_env()
    if admin_user:
        kwargs = {
            "account": os.environ["SNOWFLAKE_ACCOUNT"],
            "user": admin_user,
            "role": admin_role,
            "password": getpass.getpass(f"Password for {admin_user}: "),
            "authenticator": "username_password_mfa",
            "client_request_mfa_token": True,
            "enable_server_session_keep_alive_auto_detection": False,
        }
        passcode = input("MFA code from authenticator app (blank = Duo push): ").strip()
        if passcode:
            kwargs["passcode"] = passcode
    else:
        kwargs = connect_kwargs()

    with sf.connect(**kwargs) as conn:
        cur = conn.cursor()
        statements = split_statements(io.StringIO(read_sql(sql_file)), remove_comments=True)
        for stmt, _ in statements:
            if not stmt.strip():
                continue
            first_line = stmt.strip().splitlines()[0][:80]
            try:
                cur.execute(stmt)
            except sf.errors.ProgrammingError as exc:
                typer.secho(f"FAILED  {first_line}\n        {exc.msg}", fg="red")
                raise typer.Exit(1)
            typer.secho(f"ok      {first_line}", fg="green")
            if cur.description and cur.rowcount and cur.rowcount <= 20:
                cols = [d[0] for d in cur.description]
                for row in cur.fetchall():
                    print("        " + ", ".join(f"{c}={v}" for c, v in zip(cols, row)))


if __name__ == "__main__":
    app()
