"""Upload local Parquet files to @RAW_STAGE and load RAW_CONVERSATIONS (`make load`).

    .venv/bin/python scripts/load_raw.py                 # all files in data/raw/default/train
    .venv/bin/python scripts/load_raw.py --glob 0003.parquet   # one small file, for a test

Replaces the table's rows each run. id = "<file>-<row>", e.g. "0000-000001".
Run `make download` and sql/01_setup.sql first.
"""

import sys
from pathlib import Path

import typer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from convo import db  # noqa: E402
from convo.config import ROOT  # noqa: E402

STAGE_PATH = "@RAW_STAGE/parquet/"
app = typer.Typer(add_completion=False)


@app.command()
def main(
    src: Path = typer.Option(ROOT / "data" / "raw" / "default" / "train", help="Parquet folder."),
    glob: str = typer.Option("*.parquet", help="Which files to load."),
) -> None:
    files = sorted(src.resolve().glob(glob))
    if not files:
        raise typer.BadParameter(f"no {glob} in {src}; run `make download` first")

    with db.connect() as conn:
        cur = conn.cursor()
        cur.execute(f"REMOVE {STAGE_PATH}")
        for f in files:
            cur.execute(f"PUT 'file://{f}' {STAGE_PATH} AUTO_COMPRESS=FALSE OVERWRITE=TRUE PARALLEL=8")
            print(f"uploaded {f.name} ({f.stat().st_size / 1e6:,.0f} MB): {cur.fetchone()[6]}")

        cur.execute("TRUNCATE TABLE RAW_CONVERSATIONS")
        cur.execute(f"""
            COPY INTO RAW_CONVERSATIONS (id, conversations)
            FROM (
                SELECT REPLACE(SPLIT_PART(METADATA$FILENAME, '/', -1), '.parquet', '')
                       || '-' || LPAD(METADATA$FILE_ROW_NUMBER, 6, '0'),
                       $1:conversations
                FROM {STAGE_PATH}
            )
            FILE_FORMAT = (TYPE = PARQUET)
            PATTERN = '.*[.]parquet'
            ON_ERROR = ABORT_STATEMENT
            FORCE = TRUE
        """)
        for r in cur.fetchall():
            print(f"copied {r[0]}: {r[1]}, {r[3]:,} rows")
        count = cur.execute("SELECT COUNT(*) FROM RAW_CONVERSATIONS").fetchone()[0]
        print(f"RAW_CONVERSATIONS: {count:,} rows")


if __name__ == "__main__":
    app()
