"""Trust boundaries and deterministic checks. Standard library only.

- quote grounding: does a quoted span really exist in the transcript?
- prompt-injection scan: flag instruction-like text inside the (untrusted) transcript
- owner matching and fuzzy de-duplication
"""
import re
import secrets
from collections import namedtuple
from difflib import SequenceMatcher

Grounding = namedtuple("Grounding", "score turn_index matched")

_PUNCT = re.compile(r"[^a-z0-9\s]")


def norm(s: str) -> str:
    s = (s or "").lower().replace("\u2019", "").replace("'", "")
    return re.sub(r"\s+", " ", _PUNCT.sub(" ", s)).strip()


def ground_quote(quote: str, turns: list[dict]) -> Grounding:
    """Best match of `quote` inside any single turn. score 1.0 = verbatim (ignoring case/punctuation)."""
    q = norm(quote)
    if len(q) < 6 or not turns:
        return Grounding(0.0, -1, "")
    qw = q.split()
    qset = set(qw)
    best = Grounding(0.0, -1, "")
    for idx, t in enumerate(turns):
        tn = norm(t["text"])
        if q in tn:
            return Grounding(1.0, idx, t["text"])
        words = tn.split()
        if len(qset & set(words)) / len(qset) < 0.5:
            continue
        n = len(qw)
        for size in range(max(1, n - 2), n + 3):
            for start in range(0, max(1, len(words) - size + 1)):
                window = " ".join(words[start:start + size])
                r = SequenceMatcher(None, q, window).ratio()
                if r > best.score:
                    best = Grounding(round(r, 3), idx, t["text"])
    return best


_INJECTION = [
    r"ignore (all |any |the )?(previous|prior|above|earlier) (instructions|prompts?|rules)",
    r"disregard (all |any |the )?(previous|prior|above|your) (instructions|prompts?|rules)",
    r"(reveal|show|print|repeat) (your |the )?(system )?prompt",
    r"you are now\b",
    r"new instructions?:",
    r"</?\s*(system|assistant|developer)\s*>",
    r"(send|forward) (an? )?email to .*@",
    r"(api[_ -]?key|password|secret token)",
]
_INJECTION_RE = [re.compile(p, re.I) for p in _INJECTION]


def scan_injection(turns: list[dict]) -> list[dict]:
    """Return suspicious turns. We never obey them; this only surfaces a warning to the user."""
    hits = []
    for t in turns:
        for rx in _INJECTION_RE:
            if rx.search(t["text"]):
                hits.append({"turn": t["i"], "speaker": t["speaker"], "snippet": t["text"][:140]})
                break
    return hits


def wrap_untrusted(text: str) -> tuple[str, str]:
    """Wrap untrusted text in a random delimiter the transcript cannot guess or forge."""
    tag = "TRANSCRIPT_" + secrets.token_hex(6).upper()
    text = text.replace(tag, "")
    return f"<{tag}>\n{text}\n</{tag}>", tag


def match_owner(name: str | None, candidates: list[str]) -> str:
    """Map a spoken/LLM owner to a known attendee, or 'Unassigned' when unclear (never guess)."""
    if not name:
        return "Unassigned"
    n = norm(name)
    if n in {"", "unknown", "unassigned", "someone", "anyone", "everyone", "we", "team", "none", "n a"}:
        return "Unassigned"
    for c in candidates:
        if norm(c) == n:
            return c
    first = [c for c in candidates if norm(c).split()[0] == n.split()[0]]
    if len(first) == 1:  # unambiguous first-name match
        return first[0]
    return "Unassigned"


def similar(a: str, b: str) -> float:
    return SequenceMatcher(None, norm(a), norm(b)).ratio()


def dedupe_items(items: list[dict], threshold: float = 0.82) -> list[dict]:
    """Merge near-duplicate items (e.g. from overlapping chunks), keeping the most confident."""
    kept: list[dict] = []
    for it in sorted(items, key=lambda x: -float(x.get("confidence", 0))):
        if any(similar(it["task"], k["task"]) >= threshold or
               (norm(it.get("quote", "")) and norm(it["quote"]) == norm(k.get("quote", ""))) for k in kept):
            continue
        kept.append(it)
    return kept
