"""FastAPI app: REST + Server-Sent Events for live agent progress."""
import json
import os
import re
from contextlib import asynccontextmanager
from datetime import date

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse

from . import audio, db, events, runner
from .agents.action import draft_email
from .auth import current_user
from .config import settings
from .integrations import dispatch, google
from .llm import get_llm
from .schemas import ApproveIn, TrelloIn
from .secrets_store import encrypt
from .transcript import duration_label, parse_transcript, speakers

AUDIO_EXT = (".mp3", ".wav", ".m4a", ".mp4", ".ogg", ".webm", ".flac")
MAX_UPLOAD = 25 * 1024 * 1024


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="Align API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings().cors_origins, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


@app.get("/health")
def health():
    s = settings()
    llm = get_llm()
    return {"ok": True, "providers": [p for p in s.llm_providers if llm.configured(p)], "auth": not s.auth_disabled}


def _attendees(emails: list[str], turn_speakers: list[str]) -> list[dict]:
    """Attach a display name to each email by matching the address to a transcript speaker."""
    out = []
    for e in emails:
        local = re.split(r"[._+-]", e.split("@")[0].lower())
        hits = [s for s in turn_speakers if s.lower().split()[0] == local[0]]
        name = hits[0] if len(hits) == 1 else " ".join(w.capitalize() for w in local)
        out.append({"email": e, "name": name})
    return out


def _owned_run(run_id: str, user: dict) -> dict:
    run = db.get_run(run_id, user["id"])
    if not run:
        raise HTTPException(404, "Run not found.")
    return run


@app.post("/meetings", status_code=202)
async def create_meeting(title: str = Form("Untitled meeting"), meeting_date: str = Form(""), attendees: str = Form("[]"),
                         transcript: str = Form(""), verifier: bool = Form(True), tone: str = Form("formal"),
                         file: UploadFile | None = File(None), user: dict = Depends(current_user)):
    text = transcript
    if file is not None and file.filename:
        data = await file.read()
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "File is too large. The limit is 25 MB.")
        if file.filename.lower().endswith(AUDIO_EXT):
            try:
                text = audio.transcribe(data, file.filename)
            except ValueError as e:
                raise HTTPException(422, str(e))
        else:
            text = data.decode("utf-8", errors="ignore")
    turns = parse_transcript(text)
    if not turns:
        raise HTTPException(422, "The transcript is empty. Paste text or upload a .txt, .vtt or .srt file.")
    try:
        emails = [a for a in json.loads(attendees) if isinstance(a, str) and "@" in a][:50]
        d = date.fromisoformat(meeting_date) if meeting_date else date.today()
    except (ValueError, TypeError):
        raise HTTPException(422, "Check the date (YYYY-MM-DD) and attendee list.")
    people = _attendees(emails, speakers(turns))
    meeting_id = db.create_meeting(user, title.strip()[:200] or "Untitled meeting", d.isoformat(), people, text)
    run_id = db.create_run(meeting_id, user["id"], verifier)
    runner.start(run_id, {"meeting": {"id": meeting_id, "user_id": user["id"], "title": title, "date": d.isoformat(),
                                      "attendees": people, "tone": "casual" if tone == "casual" else "formal"},
                          "turns": turns, "verifier_enabled": verifier, "stats": {}})
    return {"meeting_id": meeting_id, "run_id": run_id, "turns": len(turns), "duration": duration_label(turns), "speakers": len(speakers(turns))}


@app.post("/preview")
async def preview(transcript: str = Form(""), file: UploadFile | None = File(None), user: dict = Depends(current_user)):
    """Parse a transcript without running agents (powers the preview card)."""
    if file is not None and file.filename and not file.filename.lower().endswith(AUDIO_EXT):
        transcript = (await file.read()).decode("utf-8", errors="ignore")
    turns = parse_transcript(transcript)
    return {"turns": turns[:200], "count": len(turns), "speakers": speakers(turns), "duration": duration_label(turns)}


@app.get("/runs/{run_id}/events")
def stream(run_id: str, after: int = -1, user: dict = Depends(current_user)):
    _owned_run(run_id, user)

    def gen():
        for ev in events.follow(run_id, after):
            if ev is None:
                yield ": keepalive\n\n"
            else:
                yield f"id: {ev['seq']}\nevent: {ev['type']}\ndata: {json.dumps({**ev['data'], 'seq': ev['seq']})}\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/runs/{run_id}")
def get_run(run_id: str, user: dict = Depends(current_user)):
    run = _owned_run(run_id, user)
    st = runner.snapshot(run_id)
    items = st.get("approval", {}).get("items") if run["status"] == "completed" and st.get("approval") else st.get("items", [])
    return {"id": run_id, "status": run["status"], "error": run["error"], "title": run["title"], "date": run["date"],
            "attendees": run["attendees"], "summary": st.get("summary", run["summary"] or ""), "decisions": st.get("decisions", []),
            "items": [i for i in (items or []) if i["status"] != "repair"], "drafts": st.get("drafts", []),
            "turns": st.get("turns", []), "injection": st.get("injection", []), "stats": run["stats"] or st.get("stats", {}),
            "results": (run["result"] or {}).get("results", st.get("results", [])), "done": db.done_map(run_id),
            "verifier_enabled": bool(run.get("verifier_enabled", 1))}


@app.post("/runs/{run_id}/approve", status_code=202)
def approve(run_id: str, body: ApproveIn, user: dict = Depends(current_user)):
    run = _owned_run(run_id, user)
    if run["status"] != "awaiting_approval":
        raise HTTPException(409, "This run is not waiting for approval.")
    st = runner.snapshot(run_id)
    known = {i["id"]: i for i in st.get("items", [])}
    for i in body.items:  # approved items must come from this run; new manual rows get an explicit 'manual:' id
        if i.id not in known and not i.id.startswith("manual-"):
            raise HTTPException(422, f"Unknown item {i.id}.")
    runner.resume(run_id, body.model_dump())
    return {"ok": True}


@app.post("/runs/{run_id}/draft")
def regenerate_draft(run_id: str, tone: str = "formal", user: dict = Depends(current_user)):
    _owned_run(run_id, user)
    st = runner.snapshot(run_id)
    if not st:
        raise HTTPException(404, "Run state not found.")
    return draft_email(st, get_llm(), "casual" if tone == "casual" else "formal")


@app.post("/runs/{run_id}/cancel")
def cancel(run_id: str, user: dict = Depends(current_user)):
    _owned_run(run_id, user)
    runner.cancel(run_id)
    return {"ok": True}


@app.post("/runs/{run_id}/retry/{kind}")
def retry(run_id: str, kind: str, user: dict = Depends(current_user)):
    run = _owned_run(run_id, user)
    res = run["result"] or {}
    actions = {a["id"]: a for a in res.get("actions", [])}
    results = res.get("results", [])
    for n, r in enumerate(results):
        if r["kind"] == kind and r["status"] == "failed" and r["id"] in actions:
            results[n] = dispatch.execute_action(user["id"], actions[r["id"]])
            events.emit(run_id, "action_result", results[n])
    res["results"] = results
    db.update_run(run_id, result=res)
    return {"results": results}


@app.get("/meetings")
def meetings(user: dict = Depends(current_user)):
    return db.list_meetings(user["id"])


@app.post("/items/{item_id}/done")
def mark_done(item_id: str, done: bool = True, user: dict = Depends(current_user)):
    if not db.set_item_done(item_id, user["id"], done):
        raise HTTPException(404, "Task not found.")
    return {"ok": True}


# ---- integrations -----------------------------------------------------------
@app.get("/integrations")
def integrations(user: dict = Depends(current_user)):
    connected = db.list_integrations(user["id"])
    s = settings()
    return {"google": "google" in connected, "trello": "trello" in connected,
            "google_available": bool(s.google_client_id and s.google_client_secret)}


@app.get("/integrations/google/connect")
def google_connect(user: dict = Depends(current_user)):
    if not settings().google_client_id:
        raise HTTPException(422, "Google OAuth is not configured on the server (GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET).")
    return {"url": google.auth_url(user["id"])}


@app.get("/integrations/google/callback")
def google_callback(code: str = "", state: str = ""):
    user_id = google.read_state(state)
    front = settings().frontend_url.rstrip("/")
    if not user_id or not code:
        return RedirectResponse(f"{front}/settings?error=google")
    try:
        google.exchange_code(user_id, code)
    except Exception:
        return RedirectResponse(f"{front}/settings?error=google")
    return RedirectResponse(f"{front}/settings?connected=google")


@app.post("/integrations/trello")
def trello_connect(body: TrelloIn, user: dict = Depends(current_user)):
    db.save_integration(user["id"], "trello", encrypt(body.model_dump()))
    return {"ok": True}


@app.delete("/integrations/{provider}")
def disconnect(provider: str, user: dict = Depends(current_user)):
    if provider not in ("google", "trello"):
        raise HTTPException(404, "Unknown integration.")
    db.delete_integration(user["id"], provider)
    return {"ok": True}


@app.delete("/me/data")
def delete_data(user: dict = Depends(current_user)):
    saver = getattr(runner.graph(), "checkpointer", None)
    for rid in db.run_ids(user["id"]):
        events.clear(rid)
        try:
            saver.delete_thread(rid)
        except Exception:
            pass
    db.delete_user_data(user["id"])
    return {"ok": True}


# ---- metrics & digest ---------------------------------------------------------
@app.get("/metrics")
def metrics(user: dict = Depends(current_user)):
    path = os.path.join(settings().evals_dir, "results", "latest.json")
    if not os.path.exists(path):
        return JSONResponse({"available": False})
    with open(path) as f:
        return {"available": True, **json.load(f)}


@app.post("/internal/digest")
def digest(x_digest_secret: str = Header(default="")):
    """Called weekly by GitHub Actions. Emails each owner their overdue tasks (needs that user's Google connection)."""
    secret = settings().digest_secret
    if not secret or x_digest_secret != secret:
        raise HTTPException(403, "Forbidden")
    rows = db.overdue_by_owner()
    by_user: dict[str, list[dict]] = {}
    for r in rows:
        by_user.setdefault(r["user_id"], []).append(r)
    sent = skipped = 0
    for uid, items in by_user.items():
        email = items[0]["owner_email"]
        body = "Overdue action items:\n\n" + "\n".join(f"- {i['task']} ({i['owner']}, due {i['deadline']}) from {i['title']}" for i in items)
        if email and "google" in db.list_integrations(uid):
            try:
                google.send_email(uid, [email], "Align: your overdue action items", body)
                sent += 1
                continue
            except Exception:
                pass
        skipped += 1
    return {"users": len(by_user), "sent": sent, "skipped": skipped}
