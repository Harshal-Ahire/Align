"""Runs the graph in a worker thread, streams progress to the event bus, and persists results."""
import threading
from langgraph.types import Command

from . import db, events, memory
from .config import settings
from .graph import build_graph, make_checkpointer

_graph = None
_cancelled: set[str] = set()
_lock = threading.Lock()


def graph():
    global _graph
    with _lock:
        if _graph is None:
            _graph = build_graph(make_checkpointer())
        return _graph


def _cfg(run_id: str) -> dict:
    return {"configurable": {"thread_id": run_id}, "recursion_limit": settings().recursion_limit}


def snapshot(run_id: str) -> dict:
    """Current graph state (survives restarts via the checkpointer)."""
    try:
        return dict(graph().get_state(_cfg(run_id)).values or {})
    except Exception:
        return {}


def _drive(run_id: str, payload) -> None:
    g = graph()
    try:
        for _ in g.stream(payload, _cfg(run_id), stream_mode="updates"):
            if run_id in _cancelled:
                db.update_run(run_id, status="cancelled")
                events.emit(run_id, "run_cancelled", {})
                return
        snap = g.get_state(_cfg(run_id))
        st = dict(snap.values or {})
        if snap.next:  # paused at the approval interrupt: nothing with side effects has run yet
            db.update_run(run_id, status="awaiting_approval", stats=st.get("stats", {}),
                          result={"n_items": sum(1 for i in st.get("items", []) if i["status"] in ("verified", "flagged"))})
            events.emit(run_id, "awaiting_approval", {"stats": st.get("stats", {})})
            return
        _finish(run_id, st)
    except Exception as e:
        db.update_run(run_id, status="failed", error=str(e)[:500])
        events.emit(run_id, "run_failed", {"error": str(e)[:300], "hint": _hint(e)})


def _hint(e: Exception) -> str:
    msg = str(e).lower()
    if "no llm provider" in msg:
        return "Set GEMINI_API_KEY, GROQ_API_KEY or OLLAMA_URL on the server."
    if "429" in msg or "rate" in msg:
        return "A model provider rate limit was reached. Wait a minute and try again."
    if "empty" in msg:
        return "Paste or upload a transcript with at least one line of speech."
    return "Try again. If it keeps failing, check the server logs."


def _finish(run_id: str, st: dict) -> None:
    meeting = st["meeting"]
    approved = [i for i in st["approval"]["items"] if i.get("status") == "verified"]
    db.save_items(meeting["id"], run_id, meeting["user_id"], approved)
    db.update_meeting(meeting["id"], summary=st.get("summary", ""))
    db.update_run(run_id, status="completed", stats=st.get("stats", {}),
                  result={"actions": st.get("actions", []), "results": st.get("results", []), "n_items": len(approved)})
    if st.get("summary"):
        memory.remember(meeting["id"], meeting["user_id"], f"{meeting['title']}: {st['summary']}")
    events.emit(run_id, "run_completed", {"results": st.get("results", []), "stats": st.get("stats", {})})


def start(run_id: str, state: dict) -> None:
    events.emit(run_id, "run_started", {"verifier_enabled": state.get("verifier_enabled", True)})
    threading.Thread(target=_drive, args=(run_id, state), daemon=True).start()


def resume(run_id: str, approval: dict) -> None:
    db.update_run(run_id, status="running")
    threading.Thread(target=_drive, args=(run_id, Command(resume=approval)), daemon=True).start()


def cancel(run_id: str) -> None:
    _cancelled.add(run_id)
    db.update_run(run_id, status="cancelled")
    events.emit(run_id, "run_cancelled", {})
