"""convo CLI: check, ask, search, eval, agent, curate, train."""

import time
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from convo import cortex, db
from convo.config import settings

app = typer.Typer(add_completion=False, no_args_is_help=True)
eval_app = typer.Typer(no_args_is_help=True, help="Evaluate answers on EVAL_200 with an LLM judge.")
app.add_typer(eval_app, name="eval")
console = Console()


@app.callback()
def main() -> None:
    """convo-lab: RAG evaluation and fine-tuning."""


@app.command()
def check() -> None:
    """Smoke test: Snowflake session plus one tiny AI_COMPLETE per configured model."""
    with db.connect() as conn:
        cur = conn.cursor()
        row = cur.execute(
            "select current_user(), current_role(), current_warehouse(), "
            "current_database() || '.' || current_schema(), current_region()"
        ).fetchone()
        console.print("[bold]session[/] user={} role={} warehouse={} schema={} region={}".format(*row))

        table = Table("role", "model", "secs", "reply")
        ok = True
        for role, name in settings()["models"].items():
            start = time.time()
            try:
                reply = cortex.complete(cur, name, "Reply with exactly: OK", max_tokens=10)
            except Exception as exc:  # noqa: BLE001 - show any failure in the table
                ok, reply = False, f"[red]{str(exc)[:80]}[/]"
            table.add_row(role, name, f"{time.time() - start:.1f}", str(reply).strip()[:40])
        console.print(table)
    if not ok:
        raise typer.Exit(1)


def print_hits(hits: list[dict]) -> None:
    table = Table("pair_id", "segment", "type", "language", "example")
    for hit in hits:
        table.add_row(hit["pair_id"], str(hit["segment_idx"]), hit["task_type"], hit["language"], hit["chunk"][:110].replace("\n", " "))
    console.print(table)


@app.command()
def search(
    query: str,
    task_type: str = typer.Option(None, "--type", help="Only this task type, e.g. code."),
    k: int = typer.Option(settings()["retrieval"]["k"], help="Number of examples."),
) -> None:
    """Find similar answer segments with Cortex Search."""
    from convo.search import search as run_search

    with db.connect() as conn:
        print_hits(run_search(conn.cursor(), query, task_type=task_type, k=k))


@app.command()
def ask(
    question: str,
    task_type: str = typer.Option(None, "--type", help="Retrieve only this task type, e.g. code."),
    k: int = typer.Option(settings()["retrieval"]["k"], help="Number of retrieved examples."),
    no_rag: bool = typer.Option(False, "--no-rag", help="Answer without retrieval."),
) -> None:
    """Answer a question using similar examples (RAG)."""
    from convo.ask import ask as run_ask

    with db.connect() as conn:
        answer, hits = run_ask(conn.cursor(), question, task_type=task_type, k=k, use_rag=not no_rag)
    console.print(answer, markup=False)
    if hits:
        console.print("\n[bold]retrieved examples[/]")
        print_hits(hits)


@eval_app.command("run")
def eval_run(
    run_id: str = typer.Option(None, help="Label for this run. Default: rag-<date>."),
    k: int = typer.Option(settings()["retrieval"]["k"], help="Retrieved examples for the rag variant."),
    limit: int = typer.Option(None, help="Only the first N eval questions (for a quick test)."),
    replace: bool = typer.Option(False, "--replace", help="Overwrite this run's no_rag/rag rows."),
) -> None:
    """Answer EVAL_200 with and without RAG (Cortex), then judge both."""
    from convo import eval as ev

    run_id = run_id or f"rag-{time.strftime('%Y%m%d')}"
    with db.connect() as conn:
        cur = conn.cursor()
        start_run(cur, run_id, ["no_rag", "rag"], replace)
        console.print(f"run {run_id}: generating no_rag and rag answers with {cortex.model('generate')}")
        ev.run_cortex(cur, run_id, k=k, limit=limit)
        console.print(f"judging with {cortex.model('judge')}")
        print_judged(ev.judge(cur, run_id), run_id)
        print_report(cur, run_id, "no_rag", "rag", markdown=False)


@eval_app.command("local")
def eval_local(
    adapter: Path = typer.Option(Path("mlx/adapters"), help="Folder with the trained LoRA adapter."),
    task_type: str = typer.Option("code", "--type", help="Task type the adapter was trained on."),
    run_id: str = typer.Option(None, help="Label for this run. Default: mlx-<date>."),
    limit: int = typer.Option(None, help="Only the first N eval questions (for a quick test)."),
    replace: bool = typer.Option(False, "--replace", help="Overwrite this run's mlx rows."),
) -> None:
    """Answer EVAL_200 locally with the MLX base model and base + LoRA, then judge both."""
    from convo import eval as ev
    from convo import train as mlx_local

    if not (adapter / "adapters.safetensors").exists():
        raise typer.BadParameter(f"no adapters.safetensors in {adapter}; run `convo train` first")
    run_id = run_id or f"mlx-{time.strftime('%Y%m%d')}"
    model = mlx_local.base_model()
    with db.connect() as conn:
        cur = conn.cursor()
        start_run(cur, run_id, ["mlx_base", "mlx_lora"], replace)
        rows = ev.eval_rows(cur, task_type=task_type, limit=limit)
    # Generation is slow: do it with no Snowflake session open.
    console.print(f"run {run_id}: {len(rows)} {task_type} questions, base model {model}")
    base_answers = mlx_local.generate_answers(rows, model)
    console.print(f"base + adapter {adapter}")
    lora_answers = mlx_local.generate_answers(rows, model, adapter)
    with db.connect() as conn:
        cur = conn.cursor()
        ev.store_answers(cur, run_id, "mlx_base", model, base_answers, generate=False)
        ev.store_answers(cur, run_id, "mlx_lora", f"{model} + LoRA", lora_answers, generate=False)
        print_judged(ev.judge(cur, run_id), run_id)
        print_report(cur, run_id, "mlx_base", "mlx_lora", markdown=False)


@eval_app.command("judge")
def eval_judge(run_id: str = typer.Option(None, help="Run to judge. Default: the latest run.")) -> None:
    """Judge rows that have no score yet (e.g. after an invalid judge reply or score)."""
    from convo import eval as ev

    with db.connect() as conn:
        cur = conn.cursor()
        run_id = resolve_run_id(cur, run_id)
        console.print(f"run {run_id}")
        print_judged(ev.judge(cur, run_id), run_id)


@eval_app.command("report")
def eval_report(
    run_id: str = typer.Option(None, help="Run to report. Default: the latest run."),
    base: str = typer.Option(None, help="Baseline variant. Default: no_rag (or mlx_base for mlx runs)."),
    new: str = typer.Option(None, help="Variant to compare. Default: rag (or mlx_lora for mlx runs)."),
    markdown: bool = typer.Option(False, "--markdown", help="Print a Markdown table."),
) -> None:
    """Mean judge scores and win rate by task type, read from EVAL_RUNS (no new Cortex calls)."""
    from convo import eval as ev

    with db.connect() as conn:
        cur = conn.cursor()
        run_id = resolve_run_id(cur, run_id)
        is_mlx = "mlx_base" in ev.existing_variants(cur, run_id)
        base = base or ("mlx_base" if is_mlx else "no_rag")
        new = new or ("mlx_lora" if is_mlx else "rag")
        print_report(cur, run_id, base, new, markdown=markdown)


def resolve_run_id(cur, run_id: str | None) -> str:
    from convo import eval as ev

    resolved = run_id or ev.latest_run_id(cur)
    if resolved is None:
        raise typer.BadParameter("EVAL_RUNS is empty; run `convo eval run` first")
    if not ev.existing_variants(cur, resolved):
        raise typer.BadParameter(f"run {resolved!r} has no answers")
    return resolved


def print_judged(counts: tuple[int, int], run_id: str) -> None:
    judged, failed = counts
    console.print(f"judged {judged} answers with {cortex.model('judge')}")
    if failed:
        console.print(f"[yellow]{failed} answers got no score (invalid judge reply or score); retry: convo eval judge --run-id {run_id}[/]")


def start_run(cur, run_id: str, variants: list[str], replace: bool) -> None:
    """Refuse to mix new answers into an existing run unless --replace is given."""
    from convo import eval as ev

    clash = ev.existing_variants(cur, run_id) & set(variants)
    if clash and not replace:
        raise typer.BadParameter(f"run {run_id} already has {sorted(clash)}; pass --replace or another --run-id")
    ev.delete_run(cur, run_id, variants)


def print_report(cur, run_id: str, base: str, new: str, *, markdown: bool) -> None:
    from convo import eval as ev

    rows = ev.report(cur, run_id, base, new)
    headers = [h.replace("base", base).replace("new", new) for h in ev.REPORT_COLUMNS]
    cells = [["" if value is None else str(value) for value in row] for row in rows]
    if markdown:
        print("| " + " | ".join(headers) + " |")
        print("|" + "---|" * len(headers))
        for row in cells:
            print("| " + " | ".join(row) + " |")
        return
    table = Table(*headers, title=f"run {run_id}: {new} vs {base} (scores 1-5; win/tie/loss on correctness)")
    for row in cells:
        table.add_row(*row)
    console.print(table)


@app.command()
def agent(question: str) -> None:
    """Answer a question about the data by choosing between SQL and search."""
    from convo import agent as ag

    def show(step: dict) -> None:
        console.print(f"[bold cyan]tool[/] {step['call']}", markup=True, highlight=False)
        console.print(f"[dim]{step['result'][:600]}[/]", highlight=False)

    final, trace = ag.answer(question, on_step=show)
    console.print(f"\n[bold]answer[/] ({len(trace)} tool calls)")
    console.print(final, markup=False)


@app.command()
def curate(
    task_type: str = typer.Option("code", "--type", help="Task type to train on."),
    n: int = typer.Option(3000, help="Number of conversations."),
) -> None:
    """Build the training table in Snowflake and export mlx/data/{train,valid}.jsonl."""
    from convo import curate as cu

    with db.connect() as conn:
        cur = conn.cursor()
        table = cu.build_table(cur, task_type, n)
        counts = cu.export_jsonl(cur, table)
        console.print(f"{table}: {sum(counts.values())} conversations -> {cu.DATA_DIR} {counts}")
        by_language = cur.execute(
            f"SELECT language, COUNT(*) FROM {table} GROUP BY 1 ORDER BY 2 DESC LIMIT 8"
        ).fetchall()
        console.print("top languages: " + ", ".join(f"{lang} {count}" for lang, count in by_language))


@app.command()
def train(
    model: str = typer.Option(None, help="MLX model. Default: [mlx].base_model in config.toml."),
    iters: int = typer.Option(None, help="Training iterations. Default: mlx/lora_config.yaml."),
    adapter: Path = typer.Option(Path("mlx/adapters"), help="Where to save the adapter."),
    data: Path = typer.Option(Path("mlx/data"), help="Folder with train.jsonl and valid.jsonl."),
) -> None:
    """Fine-tune a LoRA adapter with mlx_lm.lora (settings in mlx/lora_config.yaml)."""
    from convo import train as mlx_local

    if not (data / "train.jsonl").exists():
        raise typer.BadParameter(f"no {data}/train.jsonl; run `convo curate` first")
    log_path = mlx_local.train(model, iters, adapter, data)
    console.print(f"adapter in {adapter}, log in {log_path}")
