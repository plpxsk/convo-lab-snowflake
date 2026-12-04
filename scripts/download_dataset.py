"""Download the dataset's Parquet files from Hugging Face into data/raw/ (`make download`).

    .venv/bin/python scripts/download_dataset.py            # ~730 MB, resumable
    .venv/bin/python scripts/download_dataset.py --dry-run  # list files and sizes only

Uses Hugging Face's Parquet conversion (refs/convert/parquet). The files are read
locally for MLX and can be PUT to a Snowflake stage as-is (COPY INTO reads Parquet).
"""

import sys
from pathlib import Path

import typer
from huggingface_hub import HfApi, snapshot_download

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from convo.config import ROOT, settings  # noqa: E402

REVISION = "refs/convert/parquet"
PATTERN = "default/train/*.parquet"

app = typer.Typer(add_completion=False)


@app.command()
def main(
    out: Path = typer.Option(ROOT / "data" / "raw", help="Download folder."),
    dry_run: bool = typer.Option(False, "--dry-run", help="List files and sizes, download nothing."),
) -> None:
    hf_id = settings()["dataset"]["hf_id"]
    if dry_run:
        info = HfApi().dataset_info(hf_id, revision=REVISION, files_metadata=True)
        files = [s for s in info.siblings if s.rfilename.startswith("default/train/")]
        for s in files:
            print(f"{s.rfilename:40} {s.size / 1e6:8.1f} MB")
        print(f"{len(files)} files, {sum(s.size for s in files) / 1e6:,.1f} MB total -> {out}")
        return

    path = snapshot_download(
        hf_id, repo_type="dataset", revision=REVISION, allow_patterns=[PATTERN], local_dir=out
    )
    files = sorted(Path(path).glob(PATTERN))
    size_mb = sum(f.stat().st_size for f in files) / 1e6
    print(f"{len(files)} parquet files, {size_mb:,.1f} MB in {out / 'default' / 'train'}")


if __name__ == "__main__":
    app()
