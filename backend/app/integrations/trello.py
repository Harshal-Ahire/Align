import httpx

from ..secrets_store import decrypt
from .. import db


def create_card(user_id: str, name: str, desc: str, due_iso: str | None) -> dict:
    blob = db.get_integration(user_id, "trello")
    if not blob:
        raise PermissionError("Trello is not connected")
    c = decrypt(blob)
    params = {"idList": c["list_id"], "name": name[:200], "desc": desc, "key": c["api_key"], "token": c["token"]}
    if due_iso:
        params["due"] = f"{due_iso}T17:00:00.000Z"
    r = httpx.post("https://api.trello.com/1/cards", params=params, timeout=20)
    r.raise_for_status()
    return {"url": r.json().get("shortUrl", "")}
