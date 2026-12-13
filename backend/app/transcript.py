"""Transcript parsing and chunking. Standard library only.

A *turn* is {"i": int, "speaker": str, "ts": "MM:SS" | "", "text": str}.
"""
import re

_TS = r"(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?:[.,]\d{1,3})?"
_TS_RE = re.compile(_TS)
_CUE_RE = re.compile(rf"^\s*({_TS})\s*-->\s*{_TS}")
_BRACKET_RE = re.compile(rf"^\[\s*({_TS})\s*\]\s*([^:\n]{{1,60}}?):\s*(.+)$")
_PAREN_RE = re.compile(rf"^([^:\n(]{{1,60}}?)\s*\(\s*({_TS})\s*\)\s*:\s*(.+)$")
_PLAIN_RE = re.compile(r"^([A-Za-z][\w .'\-]{0,38}?):\s+(.+)$")
_VOICE_RE = re.compile(r"<v(?:\.[\w.]+)?\s+([^>]+)>(.*?)(?:</v>)?$", re.S)
_TAG_RE = re.compile(r"</?[^>]+>")


def fmt_ts(raw: str) -> str:
    """Normalise 'HH:MM:SS.mmm' / 'MM:SS' to 'MM:SS' (or 'H:MM:SS' for long meetings)."""
    m = _TS_RE.search(raw or "")
    if not m:
        return ""
    h, mi, s = int(m.group(1) or 0), int(m.group(2)), int(m.group(3))
    return f"{h}:{mi:02d}:{s:02d}" if h else f"{mi:02d}:{s:02d}"


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", _TAG_RE.sub("", text)).strip()


def _parse_cues(text: str) -> list[dict]:
    turns = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        lines = [l for l in block.split("\n") if l.strip()]
        cue_idx = next((k for k, l in enumerate(lines) if _CUE_RE.match(l)), None)
        if cue_idx is None:
            continue
        ts = fmt_ts(_CUE_RE.match(lines[cue_idx]).group(1))
        body = " ".join(lines[cue_idx + 1:]).strip()
        speaker = "Unknown"
        v = _VOICE_RE.match(body)
        if v:
            speaker, body = v.group(1).strip(), v.group(2)
        else:
            p = _PLAIN_RE.match(_clean(body))
            if p:
                speaker, body = p.group(1).strip(), p.group(2)
        body = _clean(body)
        if body:
            turns.append({"speaker": speaker, "ts": ts, "text": body})
    return turns


def _parse_plain(text: str) -> list[dict]:
    turns: list[dict] = []
    for line in text.replace("\r\n", "\n").split("\n"):
        line = line.strip()
        if not line:
            continue
        m = _BRACKET_RE.match(line)
        if m:
            turns.append({"speaker": m.group(5).strip(), "ts": fmt_ts(m.group(1)), "text": _clean(m.group(6))})
            continue
        m = _PAREN_RE.match(line)
        if m:
            turns.append({"speaker": m.group(1).strip(), "ts": fmt_ts(m.group(2)), "text": _clean(m.group(6))})
            continue
        m = _PLAIN_RE.match(line)
        if m:
            turns.append({"speaker": m.group(1).strip(), "ts": "", "text": _clean(m.group(2))})
            continue
        if turns:
            turns[-1]["text"] = _clean(turns[-1]["text"] + " " + line)
        else:
            turns.append({"speaker": "Unknown", "ts": "", "text": _clean(line)})
    return turns


def parse_transcript(text: str) -> list[dict]:
    """Parse .vtt, .srt or plain 'Speaker: text' transcripts into turns."""
    text = (text or "").lstrip("\ufeff")
    is_cues = text.lstrip().upper().startswith("WEBVTT") or bool(re.search(r"-->", text))
    turns = _parse_cues(text) if is_cues else _parse_plain(text)
    if not turns and text.strip():
        turns = _parse_plain(text)
    for i, t in enumerate(turns):
        t["i"] = i
    return [t for t in turns if t["text"]]


def render_turn(t: dict) -> str:
    return f"[{t['ts'] or '--:--'}] {t['speaker']}: {t['text']}"


def render_turns(turns: list[dict]) -> str:
    return "\n".join(render_turn(t) for t in turns)


def chunk_turns(turns: list[dict], max_chars: int = 6000, overlap: int = 2) -> list[list[dict]]:
    """Split turns into windows of <= max_chars, repeating `overlap` turns between windows."""
    chunks: list[list[dict]] = []
    cur: list[dict] = []
    size = 0
    for t in turns:
        n = len(render_turn(t)) + 1
        if cur and size + n > max_chars:
            chunks.append(cur)
            cur = cur[-overlap:] if overlap else []
            size = sum(len(render_turn(x)) + 1 for x in cur)
        cur.append(t)
        size += n
    if cur:
        chunks.append(cur)
    return chunks


def speakers(turns: list[dict]) -> list[str]:
    seen: list[str] = []
    for t in turns:
        if t["speaker"] not in seen and t["speaker"] != "Unknown":
            seen.append(t["speaker"])
    return seen


def duration_label(turns: list[dict]) -> str:
    """Rough meeting length from the last timestamp, e.g. '32m'."""
    last = next((t["ts"] for t in reversed(turns) if t["ts"]), "")
    parts = [int(p) for p in last.split(":")] if last else []
    if not parts:
        return ""
    secs = parts[-1] + parts[-2] * 60 + (parts[-3] * 3600 if len(parts) == 3 else 0)
    return f"{max(1, round(secs / 60))}m"
