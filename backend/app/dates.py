"""Resolve spoken deadlines ('by Tuesday', 'Dec 16', 'end of week') to ISO dates. Standard library only."""
import re
from datetime import date, timedelta

_MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_DAYS = {d: i for i, d in enumerate(["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"])}
_MD = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s*(\d{4}))?\b")
_DM = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?(?:,?\s*(\d{4}))?\b")
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_IN = re.compile(r"\bin\s+(\d{1,2})\s+(day|week)s?\b")
_WD = re.compile(r"\b(?:(next|this|coming)\s+)?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b")


def _safe(y: int, m: int, d: int):
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _year_for(ref: date, m: int, d: int, explicit: str | None):
    if explicit:
        return _safe(int(explicit), m, d)
    out = _safe(ref.year, m, d)
    if out and (ref - out).days > 30:
        out = _safe(ref.year + 1, m, d)
    return out


def resolve_deadline(text: str | None, ref: date) -> date | None:
    if not text:
        return None
    t = text.lower().strip()
    if m := _ISO.search(t):
        return _safe(int(m[1]), int(m[2]), int(m[3]))
    if m := _MD.search(t):
        return _year_for(ref, _MONTHS[m[1]], int(m[2]), m[3])
    if m := _DM.search(t):
        return _year_for(ref, _MONTHS[m[2]], int(m[1]), m[3])
    if re.search(r"\b(today|tonight|eod|end of (the )?day)\b", t):
        return ref
    if "tomorrow" in t:
        return ref + timedelta(days=1)
    if m := _IN.search(t):
        n = int(m[1])
        return ref + timedelta(days=n * (7 if m[2] == "week" else 1))
    if re.search(r"end of (the )?week|\beow\b", t):
        return ref + timedelta(days=(4 - ref.weekday()) % 7 or 7) if ref.weekday() > 4 else ref + timedelta(days=4 - ref.weekday())
    if re.search(r"end of (the )?month|\beom\b", t):
        nxt = date(ref.year + (ref.month == 12), ref.month % 12 + 1, 1)
        return nxt - timedelta(days=1)
    if re.search(r"next week", t):
        return ref + timedelta(days=7 - ref.weekday())
    if m := _WD.search(t):
        target = _DAYS[m[2]]
        delta = (target - ref.weekday()) % 7 or 7
        out = ref + timedelta(days=delta)
        if m[1] == "next" and out.isocalendar()[:2] == ref.isocalendar()[:2]:
            out += timedelta(days=7)
        return out
    return None
