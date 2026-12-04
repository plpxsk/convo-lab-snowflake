"""Tiny setup check: `.venv/bin/python scripts/test_connection.py` (same as `convo check`).

Connects as CONVO_APP and sends one short AI_COMPLETE call to each model in config.toml.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from convo.cli import check  # noqa: E402

if __name__ == "__main__":
    check()
