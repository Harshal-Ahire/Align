"""Optional audio transcription via Groq's free Whisper endpoint. No speaker labels (no diarization)."""
import httpx

from .config import settings
from .transcript import fmt_ts


def transcribe(data: bytes, filename: str) -> str:
    key = settings().groq_api_key
    if not key:
        raise ValueError("Audio upload needs GROQ_API_KEY (free Whisper). Upload a .txt, .vtt or .srt transcript instead.")
    r = httpx.post("https://api.groq.com/openai/v1/audio/transcriptions", timeout=300,
                   headers={"Authorization": f"Bearer {key}"},
                   data={"model": "whisper-large-v3-turbo", "response_format": "verbose_json"},
                   files={"file": (filename, data)})
    if r.status_code >= 400:
        raise ValueError(f"Transcription failed ({r.status_code}). Files must be under the provider's size limit.")
    segs = r.json().get("segments") or []
    if not segs:
        return r.json().get("text", "")
    lines = []
    for seg in segs:
        start = int(seg["start"])
        lines.append(f"[{fmt_ts(str(start // 60) + ':' + format(start % 60, '02d'))}] Speaker: {seg['text'].strip()}")
    return "\n".join(lines)
