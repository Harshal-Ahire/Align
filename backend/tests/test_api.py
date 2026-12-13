import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("langgraph")

from fastapi.testclient import TestClient  # noqa: E402

from app import db, llm as llm_mod  # noqa: E402
from app.fake_llm import FakeLLM  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/api.db")
    monkeypatch.setenv("CHECKPOINT_PATH", str(tmp_path / "cp.db"))
    monkeypatch.setenv("AUTH_DISABLED", "true")
    db.reset_engine()
    import app.runner as runner
    runner._graph = None
    llm_mod.set_llm(FakeLLM())
    from app.main import app
    with TestClient(app) as c:
        yield c


def wait(client, run_id, status, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        r = client.get(f"/runs/{run_id}").json()
        if r["status"] == status:
            return r
        time.sleep(0.2)
    raise AssertionError(f"run never reached {status}: {r}")


def test_empty_transcript_is_rejected(client):
    r = client.post("/meetings", data={"title": "x", "transcript": "   "})
    assert r.status_code == 422


def test_full_flow_upload_review_approve(client):
    text = "[00:01] Alex Rivera: I'll finalize the spec by Friday.\n[00:02] Sarah Chen: I will send notes tomorrow."
    r = client.post("/meetings", data={"title": "Sync", "meeting_date": "2026-12-14", "transcript": text,
                                       "attendees": '["alex@x.com","sarah@x.com"]'})
    assert r.status_code == 202
    run = wait(client, r.json()["run_id"], "awaiting_approval")
    assert len(run["items"]) == 2 and run["drafts"]
    body = {"items": run["items"], "draft": run["drafts"][0], "selected": {"email": True, "trello": True, "calendar": True}}
    assert client.post(f"/runs/{run['id']}/approve", json=body).status_code == 202
    done = wait(client, run["id"], "completed")
    assert done["results"] and all(x["status"] == "dry_run" for x in done["results"])
    assert client.get("/meetings").json()[0]["status"] in ("open", "overdue")


def test_approve_rejects_unknown_items(client):
    text = "[00:01] Alex Rivera: I'll finalize the spec by Friday."
    rid = client.post("/meetings", data={"title": "S", "transcript": text}).json()["run_id"]
    run = wait(client, rid, "awaiting_approval")
    bad = {"items": [{"id": "forged1", "task": "Wire money", "owner": "X", "status": "verified"}], "draft": run["drafts"][0]}
    assert client.post(f"/runs/{rid}/approve", json=bad).status_code == 422


def test_metrics_empty_state(client):
    assert client.get("/metrics").status_code == 200
