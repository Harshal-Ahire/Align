"""Build and execute side-effect actions. Called only after the human approval step."""
from .. import db
from . import google, trello

MAX_ACTIONS = 60


def build_actions(items: list[dict], draft: dict, selected: dict, meeting: dict) -> list[dict]:
    actions: list[dict] = []
    approved = [i for i in items if i.get("status") == "verified"]
    if selected.get("email", True) and draft.get("to") and draft.get("body"):
        actions.append({"id": "email-recap", "kind": "email", "label": f"Email recap to {len(draft['to'])} attendees",
                        "payload": {"to": draft["to"], "subject": draft["subject"], "body": draft["body"]}})
    for i in approved:
        due = f" (due {i['deadline']})" if i.get("deadline") else ""
        desc = f"Owner: {i['owner']}\nFrom meeting: {meeting.get('title', '')}\nSource: \"{i.get('quote', '')}\""
        if selected.get("trello", True):
            actions.append({"id": f"trello-{i['id']}", "kind": "trello", "label": f"Trello card: {i['task']}{due}",
                            "payload": {"name": f"{i['task']} ({i['owner']})", "desc": desc, "due": i.get("deadline")}})
        if selected.get("calendar", True) and i.get("deadline"):
            actions.append({"id": f"cal-{i['id']}", "kind": "calendar", "label": f"Calendar: {i['task']} on {i['deadline']}",
                            "payload": {"title": f"{i['task']} ({i['owner']})", "desc": desc, "due": i["deadline"]}})
    return actions[:MAX_ACTIONS]


def execute_action(user_id: str, action: dict) -> dict:
    """Run one action. Not connected -> 'dry_run' (nothing leaves the app). Errors never crash the run."""
    kind, p = action["kind"], action["payload"]
    provider = "trello" if kind == "trello" else "google"
    base = {"id": action["id"], "kind": kind, "label": action["label"]}
    if provider not in db.list_integrations(user_id):
        name = "Trello" if provider == "trello" else ("Gmail" if kind == "email" else "Google Calendar")
        return {**base, "status": "dry_run", "detail": f"{name} is not connected. Previewed only; nothing was sent.", "url": ""}
    try:
        if kind == "email":
            out = google.send_email(user_id, p["to"], p["subject"], p["body"])
        elif kind == "calendar":
            out = google.create_event(user_id, p["title"], p["desc"], p["due"])
        else:
            out = trello.create_card(user_id, p["name"], p["desc"], p.get("due"))
        return {**base, "status": "ok", "detail": "Done", "url": out.get("url", "")}
    except Exception as e:  # report per-action failure so the UI can offer a retry
        return {**base, "status": "failed", "detail": str(e)[:200], "url": ""}
