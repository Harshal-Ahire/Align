"""The LangGraph state machine.

START -> ingest -> extract -> verify -> (repairable items and rounds left? back to extract, capped)
                                    -> draft -> approval [interrupt] -> execute -> END
Every node: emits SSE events, records per-node cost/latency, traces to Langfuse, and is checkpointed.
"""
import sqlite3
import time
from functools import wraps

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from . import events, memory
from .agents.action import draft_email
from .agents.extractor import extract_all, repair_items
from .agents.verifier import verify_items
from .config import settings
from .guardrails import scan_injection
from .integrations.dispatch import build_actions, execute_action
from .llm import get_llm
from .schemas import AlignState
from .tracing import end_scope, merge_stats, now_iso, start_scope, trace_node
from .transcript import chunk_turns, render_turns


def _counts(items: list[dict]) -> dict:
    c = {"verified": 0, "flagged": 0, "rejected": 0, "repair": 0, "pending": 0}
    for i in items:
        c[i["status"]] = c.get(i["status"], 0) + 1
    return c


def instrument(name: str):
    """Wrap a node: SSE started/finished events, usage scope, timing, stats merge, tracing, error event."""
    def deco(fn):
        @wraps(fn)
        def wrapper(state: AlignState, config):
            run_id = config["configurable"]["thread_id"]
            user_id = state.get("meeting", {}).get("user_id", "")
            events.emit(run_id, "node_started", {"node": name, "iteration": state.get("iteration", 0)})
            usage, token = start_scope()
            t0, start = time.time(), now_iso()
            try:
                update, info = fn(state, config)
            except Exception as e:
                events.emit(run_id, "node_failed", {"node": name, "error": str(e)[:300]})
                raise
            finally:
                end_scope(token)
            wall = time.time() - t0
            update["stats"] = merge_stats(state.get("stats"), name, usage, wall)
            events.emit(run_id, "node_finished", {"node": name, "seconds": round(wall, 2), **info, "usage": usage.as_dict()})
            trace_node(run_id, user_id, name, start, now_iso(), usage, info)
            return update
        return wrapper
    return deco


@instrument("ingest")
def ingest(state: AlignState, config):
    s = settings()
    turns = state["turns"]
    if not turns or not any(t["text"].strip() for t in turns):
        raise ValueError("The transcript is empty or could not be parsed.")
    if sum(len(t["text"]) for t in turns) > s.max_transcript_chars:
        raise ValueError("The transcript is too long for this deployment.")
    inj = scan_injection(turns)
    run_id = config["configurable"]["thread_id"]
    if inj:
        events.emit(run_id, "warning", {"message": f"{len(inj)} line(s) in the transcript look like instructions to an AI. They will be treated as plain speech.", "lines": inj[:5]})
    chunks = [render_turns(c) for c in chunk_turns(turns, s.chunk_chars)]
    m = state["meeting"]
    ctx = memory.related(m.get("user_id", ""), f"{m.get('title', '')}\n{render_turns(turns[:30])}", exclude=m.get("id", ""))
    return ({"chunks": chunks, "injection": inj, "iteration": 0, "items": [], "memory_context": "\n".join(f"- {c}" for c in ctx),
             "stats": state.get("stats") or {}}, {"turns": len(turns), "chunks": len(chunks), "injection_lines": len(inj)})


@instrument("extract")
def extract(state: AlignState, config):
    llm = get_llm()
    run_id = config["configurable"]["thread_id"]
    if state.get("iteration", 0) == 0 or not any(i["status"] == "repair" for i in state.get("items", [])):
        out = extract_all(state, llm)
        return out, {"items": len(out["items"]), "decisions": len(out["decisions"]), "mode": "extract"}
    n = sum(1 for i in state["items"] if i["status"] == "repair")
    events.emit(run_id, "retry", {"iteration": state["iteration"], "max": settings().max_repair_iterations, "count": n,
                                  "reason": "Sent back to the extractor with the verifier's critique"})
    items = repair_items(state, llm)
    return {"items": items}, {"items": n, "mode": "repair"}


@instrument("verify")
def verify(state: AlignState, config):
    items, rounds = verify_items(state, get_llm())
    c = _counts(items)
    return {"items": items, "iteration": rounds}, {"counts": c, "enabled": state.get("verifier_enabled", True)}


def route_after_verify(state: AlignState) -> str:
    if any(i["status"] == "repair" for i in state["items"]) and state.get("iteration", 0) <= settings().max_repair_iterations:
        return "extract"
    return "draft"


@instrument("draft")
def draft(state: AlignState, config):
    d = draft_email(state, get_llm())
    return {"drafts": [d]}, {"emails": 1}


def approval(state: AlignState, config):
    """Human-in-the-loop gate. Nothing above this node has any side effect; nothing below runs until resumed."""
    run_id = config["configurable"]["thread_id"]
    shown = [i for i in state["items"] if i["status"] != "repair"]
    decision = interrupt({"items": shown, "drafts": state.get("drafts", []), "summary": state.get("summary", "")})
    events.emit(run_id, "approved", {})
    return {"approval": decision}


@instrument("execute")
def execute(state: AlignState, config):
    run_id = config["configurable"]["thread_id"]
    m, a = state["meeting"], state["approval"]
    # defence in depth: only items the user approved as 'verified' can ever trigger an action
    items = [i for i in a["items"] if i.get("status") == "verified"]
    actions = build_actions(items, a["draft"], a.get("selected", {}), m)
    results = []
    for act in actions:
        r = execute_action(m["user_id"], act)
        results.append(r)
        events.emit(run_id, "action_result", r)
    return {"actions": actions, "results": results, "items": [{**i} for i in a["items"]]}, \
           {"actions": len(actions), "ok": sum(r["status"] == "ok" for r in results),
            "dry_run": sum(r["status"] == "dry_run" for r in results), "failed": sum(r["status"] == "failed" for r in results)}


def build_graph(checkpointer=None):
    g = StateGraph(AlignState)
    g.add_node("ingest", ingest)
    g.add_node("extract", extract)
    g.add_node("verify", verify)
    g.add_node("draft", draft)
    g.add_node("approval", approval)
    g.add_node("execute", execute)
    g.add_edge(START, "ingest")
    g.add_edge("ingest", "extract")
    g.add_edge("extract", "verify")
    g.add_conditional_edges("verify", route_after_verify, {"extract": "extract", "draft": "draft"})
    g.add_edge("draft", "approval")
    g.add_edge("approval", "execute")
    g.add_edge("execute", END)
    return g.compile(checkpointer=checkpointer or MemorySaver())


def make_checkpointer():
    """Postgres (Supabase) in production so runs survive restarts; SQLite locally."""
    s = settings()
    url = s.database_url
    if url.startswith(("postgres://", "postgresql")):
        from langgraph.checkpoint.postgres import PostgresSaver
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool
        pool = ConnectionPool(conninfo=url.replace("postgresql+psycopg://", "postgresql://"), max_size=5, open=True,
                              kwargs={"autocommit": True, "prepare_threshold": None, "row_factory": dict_row})
        saver = PostgresSaver(pool)
        saver.setup()
        return saver
    from langgraph.checkpoint.sqlite import SqliteSaver
    return SqliteSaver(sqlite3.connect(s.checkpoint_path, check_same_thread=False))
