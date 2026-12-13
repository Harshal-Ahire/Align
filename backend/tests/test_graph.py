"""Pipeline behaviour with a deterministic fake LLM: grounding, repair loop, interrupt gate, side-effect safety."""
import pytest

pytest.importorskip("langgraph")

from langgraph.checkpoint.memory import MemorySaver  # noqa: E402
from langgraph.types import Command  # noqa: E402

from app import db, llm as llm_mod  # noqa: E402
from app.fake_llm import FakeLLM  # noqa: E402
from app.graph import build_graph  # noqa: E402
from app.transcript import parse_transcript  # noqa: E402

TRANSCRIPT = """[00:01] Alex Rivera: I'll finalize the rate-limiting spec by Friday.
[00:03] Sarah Chen: I will send the recap notes tomorrow.
[00:05] Marcus Vance: Someone should look at the audit."""


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/t.db")
    db.reset_engine()
    db.init_db()


def run(fake, verifier=True, thread="t1"):
    llm_mod.set_llm(fake)
    g = build_graph(MemorySaver())
    state = {"meeting": {"id": "m1", "user_id": "u1", "title": "Sync", "date": "2026-12-14", "tone": "formal",
                         "attendees": [{"email": "alex@x.com", "name": "Alex Rivera"}, {"email": "sarah@x.com", "name": "Sarah Chen"}]},
             "turns": parse_transcript(TRANSCRIPT), "verifier_enabled": verifier, "stats": {}}
    cfg = {"configurable": {"thread_id": thread}, "recursion_limit": 40}
    g.invoke(state, cfg)
    return g, cfg, g.get_state(cfg)


def test_verifier_rejects_hallucinated_item_and_graph_pauses_at_approval():
    g, cfg, st = run(FakeLLM(hallucinate=True))
    assert st.next == ("approval",)  # interrupted: no side effects have happened
    fake = next(i for i in st.values["items"] if "Kubernetes" in i["task"])
    assert fake["status"] == "rejected"
    assert sum(i["status"] == "verified" for i in st.values["items"]) == 2
    assert st.values["drafts"][0]["kind"] == "recap"


def test_baseline_without_verifier_keeps_hallucination():
    _, _, st = run(FakeLLM(hallucinate=True), verifier=False, thread="t2")
    assert any("Kubernetes" in i["task"] and i["status"] == "verified" for i in st.values["items"])


def test_repair_loop_fixes_unknown_owner_then_stops():
    fake = FakeLLM(wrong_owner_first=True)
    _, _, st = run(fake, thread="t3")
    first = next(i for i in st.values["items"] if "rate-limiting" in i["task"])
    assert first["owner"] == "Alex Rivera" and first["status"] == "verified"
    assert "repair" in fake.calls and st.values["iteration"] <= 3


def test_repair_loop_is_capped():
    fake = FakeLLM(always_unsupported=True)
    _, _, st = run(fake, thread="t4")
    assert all(i["status"] == "rejected" for i in st.values["items"])


def test_approval_resume_executes_dry_run_and_only_verified():
    g, cfg, st = run(FakeLLM(), thread="t5")
    items = [{**i} for i in st.values["items"]]
    items[0]["status"] = "rejected"  # user rejects one
    g.invoke(Command(resume={"items": items, "draft": {**st.values["drafts"][0]}, "selected": {"email": True, "trello": True, "calendar": True}}), cfg)
    res = g.get_state(cfg).values["results"]
    assert res and all(r["status"] == "dry_run" for r in res)  # nothing connected: nothing leaves the app
    assert all(items[0]["task"] not in r["label"] for r in res)
