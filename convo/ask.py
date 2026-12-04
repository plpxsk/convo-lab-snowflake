"""RAG: answer a question using similar examples from Cortex Search."""

from convo import cortex
from convo.search import search

INSTRUCTION = "You are a helpful assistant. Answer the question clearly and correctly."
RAG_INSTRUCTION = (
    INSTRUCTION + " Below are examples of how similar questions were answered."
    " Use them when they are relevant and ignore them when they are not."
)
MAX_TOKENS = 600


def format_context(hits: list[dict]) -> str:
    return "\n\n".join(f"Example {i}:\n{hit['chunk']}" for i, hit in enumerate(hits, 1))


def build_prompt(question: str, hits: list[dict]) -> str:
    """Prompt = instruction + retrieved examples (if any) + the question."""
    if not hits:
        return f"{INSTRUCTION}\n\nQuestion: {question}\nAnswer:"
    return f"{RAG_INSTRUCTION}\n\n{format_context(hits)}\n\nQuestion: {question}\nAnswer:"


def ask(
    cur, question: str, *, task_type: str | None = None, k: int | None = None, use_rag: bool = True
) -> tuple[str, list[dict]]:
    """Return (answer, retrieved examples)."""
    hits = search(cur, question, task_type=task_type, k=k) if use_rag else []
    prompt = build_prompt(question, hits)
    answer = cortex.complete(cur, cortex.model("generate"), prompt, max_tokens=MAX_TOKENS)
    return answer.strip(), hits
