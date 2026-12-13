import uuid
from datetime import date

from ..guardrails import ground_quote


def names_for(state: dict) -> list[str]:
    from ..transcript import speakers
    names = [a["name"] for a in state["meeting"].get("attendees", []) if a.get("name")]
    for s in speakers(state["turns"]):
        if s not in names:
            names.append(s)
    return names


def meeting_date(state: dict) -> date:
    try:
        return date.fromisoformat(state["meeting"]["date"])
    except (KeyError, ValueError):
        return date.today()


def new_item(task, owner, deadline_text, deadline, quote, confidence) -> dict:
    return {"id": uuid.uuid4().hex[:8], "task": task.strip(), "owner": owner, "deadline_text": deadline_text,
            "deadline": deadline, "quote": quote.strip(), "speaker": "", "timestamp": "", "turn": -1,
            "confidence": round(float(confidence), 2), "status": "pending", "reason": "", "critique": "", "ground": 0.0}


def locate(item: dict, turns: list[dict]) -> float:
    """Attach the supporting turn (speaker, timestamp, index) to an item; return the grounding score."""
    g = ground_quote(item["quote"], turns)
    item["ground"] = g.score
    if g.turn_index >= 0 and g.score >= 0.5:
        t = turns[g.turn_index]
        item["turn"], item["speaker"], item["timestamp"] = g.turn_index, t["speaker"], t["ts"]
    return g.score
