"""Per-node usage accounting plus Langfuse tracing over its public REST ingestion API."""
import base64
import contextvars
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

import httpx

from .config import settings


@dataclass
class Usage:
    calls: int = 0
    in_tokens: int = 0
    out_tokens: int = 0
    cost: float = 0.0          # list-price equivalent in USD (free tiers bill $0)
    latency: float = 0.0
    generations: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"calls": self.calls, "in_tokens": self.in_tokens, "out_tokens": self.out_tokens,
                "cost": round(self.cost, 6), "latency": round(self.latency, 3)}


_current: contextvars.ContextVar[Usage | None] = contextvars.ContextVar("usage", default=None)


def start_scope() -> tuple[Usage, contextvars.Token]:
    u = Usage()
    return u, _current.set(u)


def end_scope(token) -> None:
    _current.reset(token)


def record_generation(provider: str, model: str, in_tok: int, out_tok: int, cost: float, latency: float, ok: bool) -> None:
    u = _current.get()
    if u is None:
        return
    u.calls += 1
    u.in_tokens += in_tok
    u.out_tokens += out_tok
    u.cost += cost
    u.latency += latency
    u.generations.append({"provider": provider, "model": model, "in": in_tok, "out": out_tok, "latency": latency, "ok": ok})


def merge_stats(old: dict | None, node: str, usage: Usage, wall: float) -> dict:
    stats = {k: dict(v) for k, v in (old or {}).items()}
    cur = stats.get(node, {"calls": 0, "in_tokens": 0, "out_tokens": 0, "cost": 0.0, "latency": 0.0, "wall": 0.0, "runs": 0})
    for k in ("calls", "in_tokens", "out_tokens"):
        cur[k] += getattr(usage, k)
    cur["cost"] = round(cur["cost"] + usage.cost, 6)
    cur["latency"] = round(cur["latency"] + usage.latency, 3)
    cur["wall"] = round(cur["wall"] + wall, 3)
    cur["runs"] += 1
    stats[node] = cur
    return stats


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def langfuse_enabled() -> bool:
    s = settings()
    return bool(s.langfuse_public_key and s.langfuse_secret_key)


def _post(batch: list[dict]) -> None:
    s = settings()
    auth = base64.b64encode(f"{s.langfuse_public_key}:{s.langfuse_secret_key}".encode()).decode()
    try:
        httpx.post(f"{s.langfuse_host.rstrip('/')}/api/public/ingestion", json={"batch": batch},
                   headers={"Authorization": f"Basic {auth}"}, timeout=10)
    except Exception:  # tracing must never break a run
        pass


def trace_node(run_id: str, user_id: str, node: str, start: str, end: str, usage: Usage, output: dict) -> None:
    """Send one span (plus a generation per LLM call) for a finished graph node. Fire-and-forget."""
    if not langfuse_enabled():
        return
    span_id = str(uuid.uuid4())
    batch = [
        {"id": str(uuid.uuid4()), "type": "trace-create", "timestamp": start,
         "body": {"id": run_id, "name": "align-run", "userId": user_id}},
        {"id": str(uuid.uuid4()), "type": "span-create", "timestamp": end,
         "body": {"id": span_id, "traceId": run_id, "name": node, "startTime": start, "endTime": end,
                  "output": output, "metadata": usage.as_dict()}},
    ]
    for g in usage.generations:
        batch.append({"id": str(uuid.uuid4()), "type": "generation-create", "timestamp": end,
                      "body": {"id": str(uuid.uuid4()), "traceId": run_id, "parentObservationId": span_id,
                               "name": f"{node}-llm", "model": g["model"], "startTime": start, "endTime": end,
                               "usage": {"input": g["in"], "output": g["out"], "unit": "TOKENS"},
                               "metadata": {"provider": g["provider"], "latency": g["latency"], "ok": g["ok"]}}})
    threading.Thread(target=_post, args=(batch,), daemon=True).start()


now_iso = _now
