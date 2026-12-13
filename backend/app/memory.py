"""Long-term memory: embeddings of past meeting summaries, retrieved to give the extractor context.

Postgres/Supabase uses pgvector (cosine distance). SQLite (local dev) falls back to cosine in Python.
"""
import json
import math

from sqlalchemy import text

from .db import engine, is_postgres
from .llm import get_llm


def _cos(a: list[float], b: list[float]) -> float:
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else 0.0


def remember(meeting_id: str, user_id: str, summary: str) -> None:
    vec = get_llm().embed(summary)
    if not vec:
        return
    with engine().begin() as c:
        c.execute(text("DELETE FROM memories WHERE meeting_id = :m"), {"m": meeting_id})
        if is_postgres():
            c.execute(text("INSERT INTO memories (meeting_id, user_id, summary, embedding) VALUES (:m, :u, :s, CAST(:e AS vector))"),
                      {"m": meeting_id, "u": user_id, "s": summary, "e": json.dumps(vec)})
        else:
            c.execute(text("INSERT INTO memories (meeting_id, user_id, summary, embedding) VALUES (:m, :u, :s, :e)"),
                      {"m": meeting_id, "u": user_id, "s": summary, "e": json.dumps(vec)})


def related(user_id: str, query: str, k: int = 3, exclude: str = "") -> list[str]:
    """Summaries of the k most similar past meetings. Never raises: memory is best-effort."""
    try:
        vec = get_llm().embed(query)
        if not vec:
            return []
        with engine().connect() as c:
            if is_postgres():
                rows = c.execute(text("SELECT summary FROM memories WHERE user_id = :u AND meeting_id <> :x "
                                      "ORDER BY embedding <=> CAST(:e AS vector) LIMIT :k"),
                                 {"u": user_id, "x": exclude, "e": json.dumps(vec), "k": k}).all()
                return [r[0] for r in rows]
            rows = c.execute(text("SELECT summary, embedding FROM memories WHERE user_id = :u AND meeting_id <> :x "
                                  "ORDER BY created_at DESC LIMIT 200"), {"u": user_id, "x": exclude}).all()
        scored = sorted(((_cos(vec, json.loads(e)), s) for s, e in rows if e), reverse=True)
        return [s for score, s in scored[:k] if score > 0.5]
    except Exception:
        return []
