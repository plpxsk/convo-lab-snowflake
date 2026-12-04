"""Local MLX side: LoRA training and answer generation (Mac only)."""

import re
import subprocess
import sys
import time
from pathlib import Path

from convo.config import ROOT, settings
from convo.curate import to_messages

MLX_DIR = ROOT / "mlx"
LORA_CONFIG = MLX_DIR / "lora_config.yaml"
ADAPTER_DIR = MLX_DIR / "adapters"
DATA_DIR = MLX_DIR / "data"
MAX_TOKENS = 600   # same answer budget as the Cortex variants
ANSI_CODES = re.compile(r"\x1b\[[0-9;]*m")   # mlx_lm colours its output; keep the log plain


def base_model() -> str:
    return settings()["mlx"]["base_model"]


def train(
    model: str | None = None,
    iters: int | None = None,
    adapter_path: Path = ADAPTER_DIR,
    data_dir: Path = DATA_DIR,
) -> Path:
    """Run mlx_lm.lora with mlx/lora_config.yaml; tee output to mlx/logs/. Returns the log path."""
    cmd = [
        sys.executable, "-m", "mlx_lm", "lora",
        "--config", str(LORA_CONFIG),
        "--model", model or base_model(),
        "--data", str(data_dir),
        "--adapter-path", str(adapter_path),
    ]
    if iters:
        cmd += ["--iters", str(iters)]
    log_path = MLX_DIR / "logs" / f"train-{time.strftime('%Y%m%d-%H%M%S')}.log"
    print(" ".join(cmd), f"\nlog: {log_path}\n")
    with open(log_path, "w") as log:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=ROOT)
        for line in proc.stdout:
            print(line, end="")
            log.write(ANSI_CODES.sub("", line))
            log.flush()
    if proc.wait() != 0:
        raise RuntimeError(f"mlx_lm.lora failed (exit {proc.returncode}); see {log_path}")
    return log_path


def generate_answers(rows: list[dict], model: str | None = None, adapter_path: Path | None = None) -> list[dict]:
    """Answer eval rows with the local model (plus the adapter, if given). Greedy decoding."""
    from mlx_lm import generate, load   # imported here: heavy, and Mac only

    lm, tokenizer = load(model or base_model(), adapter_path=str(adapter_path) if adapter_path else None)
    answers = []
    for i, row in enumerate(rows, 1):
        turns = [{"from": "human", "value": row["question"]}]
        if row.get("system_prompt"):
            turns.insert(0, {"from": "system", "value": row["system_prompt"]})
        prompt = tokenizer.apply_chat_template(to_messages(turns), add_generation_prompt=True)
        answer = generate(lm, tokenizer, prompt=prompt, max_tokens=MAX_TOKENS, verbose=False)
        answers.append({"eval_id": row["eval_id"], "task_type": row["task_type"], "answer": answer.strip()})
        print(f"  {i}/{len(rows)} {row['eval_id']}", flush=True)
    return answers
