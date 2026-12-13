"""Persistence (SQLAlchemy Core). Works on Supabase Postgres in production and SQLite for local dev/tests."""
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (JSON, Column, DateTime, Float, ForeignKey, Integer, MetaData, String, Table, Text, create_engine,
                        delete, insert, select, text, update)

from .config import settings

metadata = MetaData()
_now = lambda: datetime.now(timezone.utc)  # noqa: E731

meetings = Table("meetings", metadata,
    Column("id", String, primary_key=True), Column("user_id", String, index=True), Column("owner_email", String),
    Column("title", String), Column("date", String), Column("attendees", JSON), Column("summary", Text, default=""),
    Column("transcript", Text), Column("created_at", DateTime(timezone=True), default=_now))

runs = Table("runs", metadata,
    Column("id", String, primary_key=True), Column("meeting_id", String, ForeignKey("meetings.id", ondelete="CASCADE")),
    Column("user_id", String, index=True), Column("status", String, default="running"),
    Column("verifier_enabled", Integer, default=1), Column("stats", JSON), Column("result", JSON), Column("error", Text),
    Column("created_at", DateTime(timezone=True), default=_now), Column("updated_at", DateTime(timezone=True), default=_now))

action_items = Table("action_items", metadata,
    Column("id", String, primary_key=True), Column("meeting_id", String, ForeignKey("meetings.id", ondelete="CASCADE"), index=True),
    Column("run_id", String), Column("user_id", String, index=True), Column("task", Text), Column("owner", String),
    Column("deadline_text", String), Column("deadline", String), Column("quote", Text), Column("speaker", String),
    Column("timestamp", String), Column("confidence", Float), Column("status", String),
    Column("done", Integer, default=0), Column("created_at", DateTime(timezone=True), default=_now))

integrations = Table("integrations", metadata,
    Column("user_id", String, primary_key=True), Column("provider", String, primary_key=True),
    Column("data", Text), Column("created_at", DateTime(timezone=True), default=_now))

_engine = None


def _url(raw: str) -> str:
    if raw.startswith("postgres://"):
        raw = raw.replace("postgres://", "postgresql+psycopg://", 1)
    elif raw.startswith("postgresql://"):
        raw = raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


def is_postgres() -> bool:
    return engine().dialect.name == "postgresql"


def engine():
    global _engine
    if _engine is None:
        url = _url(settings().database_url)
        kw = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {"pool_pre_ping": True, "connect_args": {"prepare_threshold": None}}
        _engine = create_engine(url, **kw)
    return _engine


def reset_engine() -> None:
    global _engine
    _engine = None


def init_db() -> None:
    metadata.create_all(engine())
    with engine().begin() as c:
        if is_postgres():
            try:
                c.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
                c.execute(text("CREATE TABLE IF NOT EXISTS memories (meeting_id text PRIMARY KEY, user_id text, summary text, "
                               "embedding vector(768), created_at timestamptz DEFAULT now())"))
            except Exception:
                pass
        else:
            c.execute(text("CREATE TABLE IF NOT EXISTS memories (meeting_id TEXT PRIMARY KEY, user_id TEXT, summary TEXT, "
                           "embedding TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)"))


def new_id() -> str:
    return uuid.uuid4().hex[:12]


# ---- meetings & runs --------------------------------------------------------
def create_meeting(user: dict, title: str, date_iso: str, attendees: list[dict], transcript: str) -> str:
    mid = new_id()
    with engine().begin() as c:
        c.execute(insert(meetings).values(id=mid, user_id=user["id"], owner_email=user.get("email", ""), title=title,
                                          date=date_iso, attendees=attendees, transcript=transcript))
    return mid


def create_run(meeting_id: str, user_id: str, verifier_enabled: bool = True) -> str:
    rid = new_id()
    with engine().begin() as c:
        c.execute(insert(runs).values(id=rid, meeting_id=meeting_id, user_id=user_id, status="running",
                                      verifier_enabled=int(verifier_enabled), stats={}, result={}))
    return rid


def update_run(run_id: str, **fields) -> None:
    fields["updated_at"] = _now()
    with engine().begin() as c:
        c.execute(update(runs).where(runs.c.id == run_id).values(**fields))


def get_run(run_id: str, user_id: str | None = None) -> dict | None:
    q = select(runs, meetings.c.title, meetings.c.date, meetings.c.attendees, meetings.c.summary, meetings.c.owner_email) \
        .join(meetings, meetings.c.id == runs.c.meeting_id).where(runs.c.id == run_id)
    if user_id:
        q = q.where(runs.c.user_id == user_id)
    with engine().connect() as c:
        row = c.execute(q).mappings().first()
    return dict(row) if row else None


def update_meeting(meeting_id: str, **fields) -> None:
    with engine().begin() as c:
        c.execute(update(meetings).where(meetings.c.id == meeting_id).values(**fields))


def save_items(meeting_id: str, run_id: str, user_id: str, items: list[dict]) -> None:
    with engine().begin() as c:
        c.execute(delete(action_items).where(action_items.c.run_id == run_id))
        for i in items:
            c.execute(insert(action_items).values(
                id=f"{run_id}-{i['id']}", meeting_id=meeting_id, run_id=run_id, user_id=user_id, task=i["task"], owner=i["owner"],
                deadline_text=i.get("deadline_text"), deadline=i.get("deadline"), quote=i.get("quote", ""),
                speaker=i.get("speaker", ""), timestamp=i.get("timestamp", ""), confidence=i.get("confidence", 1.0),
                status=i.get("status", "verified"), done=0))


def set_item_done(item_id: str, user_id: str, done: bool) -> bool:
    with engine().begin() as c:
        r = c.execute(update(action_items).where(action_items.c.id == item_id, action_items.c.user_id == user_id).values(done=int(done)))
    return r.rowcount > 0


def list_meetings(user_id: str) -> list[dict]:
    today = date.today().isoformat()
    with engine().connect() as c:
        ms = c.execute(select(meetings).where(meetings.c.user_id == user_id).order_by(meetings.c.created_at.desc()).limit(200)).mappings().all()
        out = []
        for m in ms:
            r = c.execute(select(runs).where(runs.c.meeting_id == m["id"]).order_by(runs.c.created_at.desc())).mappings().first()
            its = c.execute(select(action_items).where(action_items.c.meeting_id == m["id"])).mappings().all()
            open_items = [i for i in its if not i["done"]]
            overdue = any(i["deadline"] and i["deadline"] < today for i in open_items)
            run_status = r["status"] if r else "none"
            if run_status == "completed":
                status = "overdue" if overdue else ("open" if open_items else "done")
                open_count = len(open_items)
            else:
                status = "pending"  # not approved yet
                open_count = (r["result"] or {}).get("n_items", 0) if r else 0
            out.append({"id": m["id"], "run_id": r["id"] if r else None, "title": m["title"], "date": m["date"],
                        "open_tasks": open_count, "status": status, "run_status": run_status})
    return out


def delete_user_data(user_id: str) -> None:
    with engine().begin() as c:
        for t in (action_items, runs, meetings, integrations):
            c.execute(delete(t).where(t.c.user_id == user_id))
        c.execute(text("DELETE FROM memories WHERE user_id = :u"), {"u": user_id})


def overdue_by_owner() -> list[dict]:
    """Open, past-due items grouped per meeting owner (for the weekly digest)."""
    today = date.today().isoformat()
    with engine().connect() as c:
        rows = c.execute(select(action_items, meetings.c.title, meetings.c.owner_email)
                         .join(meetings, meetings.c.id == action_items.c.meeting_id)
                         .where(action_items.c.done == 0, action_items.c.deadline < today, action_items.c.deadline.isnot(None))).mappings().all()
    return [dict(r) for r in rows]


# ---- integrations -----------------------------------------------------------
def save_integration(user_id: str, provider: str, encrypted: str) -> None:
    with engine().begin() as c:
        c.execute(delete(integrations).where(integrations.c.user_id == user_id, integrations.c.provider == provider))
        c.execute(insert(integrations).values(user_id=user_id, provider=provider, data=encrypted))


def get_integration(user_id: str, provider: str) -> str | None:
    with engine().connect() as c:
        row = c.execute(select(integrations.c.data).where(integrations.c.user_id == user_id, integrations.c.provider == provider)).first()
    return row[0] if row else None


def list_integrations(user_id: str) -> list[str]:
    with engine().connect() as c:
        return [r[0] for r in c.execute(select(integrations.c.provider).where(integrations.c.user_id == user_id))]


def delete_integration(user_id: str, provider: str) -> None:
    with engine().begin() as c:
        c.execute(delete(integrations).where(integrations.c.user_id == user_id, integrations.c.provider == provider))


def run_ids(user_id: str) -> list[str]:
    with engine().connect() as c:
        return [r[0] for r in c.execute(select(runs.c.id).where(runs.c.user_id == user_id))]


def done_map(run_id: str) -> dict:
    with engine().connect() as c:
        rows = c.execute(select(action_items.c.id, action_items.c.done).where(action_items.c.run_id == run_id)).all()
    return {r[0].split("-", 1)[1]: bool(r[1]) for r in rows}
