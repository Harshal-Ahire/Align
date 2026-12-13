"""In-process event bus. Each run keeps an append-only event list that SSE clients replay and follow."""
import threading
import time
from collections import defaultdict

_TERMINAL = {"run_completed", "run_failed", "run_cancelled"}
_lock = threading.Condition()
_events: dict[str, list[dict]] = defaultdict(list)


def emit(run_id: str, type_: str, data: dict | None = None) -> None:
    if not run_id:
        return
    with _lock:
        ev = {"seq": len(_events[run_id]), "type": type_, "ts": time.time(), "data": data or {}}
        _events[run_id].append(ev)
        _lock.notify_all()


def history(run_id: str) -> list[dict]:
    with _lock:
        return list(_events.get(run_id, []))


def clear(run_id: str) -> None:
    with _lock:
        _events.pop(run_id, None)


def follow(run_id: str, after: int = -1, heartbeat: float = 15.0):
    """Yield events with seq > after until the run reaches a terminal event; yield None as a heartbeat."""
    cursor = after
    while True:
        with _lock:
            pending = [e for e in _events.get(run_id, []) if e["seq"] > cursor]
            if not pending:
                _lock.wait(timeout=heartbeat)
                pending = [e for e in _events.get(run_id, []) if e["seq"] > cursor]
        if not pending:
            yield None
            continue
        for e in pending:
            cursor = e["seq"]
            yield e
            if e["type"] in _TERMINAL:
                return
