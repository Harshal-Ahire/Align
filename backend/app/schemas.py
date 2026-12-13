"""Pydantic schemas: strict contracts for every LLM output and API payload."""
from typing import Literal, Optional, TypedDict

from pydantic import BaseModel, ConfigDict, Field


class _Loose(BaseModel):
    model_config = ConfigDict(extra="ignore")


# ---- LLM output contracts ---------------------------------------------------
class RawItem(_Loose):
    task: str = Field(min_length=3, max_length=300)
    owner: Optional[str] = None
    deadline_text: Optional[str] = None
    quote: str = Field(min_length=3, description="Verbatim words copied from the transcript")
    confidence: float = Field(default=0.5, ge=0, le=1)


class RawDecision(_Loose):
    text: str = Field(min_length=3, max_length=300)
    quote: str = ""


class ExtractionResult(_Loose):
    summary: str = ""
    decisions: list[RawDecision] = []
    items: list[RawItem] = []


class RepairedItem(_Loose):
    id: str
    drop: bool = False
    task: Optional[str] = None
    owner: Optional[str] = None
    deadline_text: Optional[str] = None
    quote: Optional[str] = None
    confidence: float = Field(default=0.5, ge=0, le=1)


class RepairBatch(_Loose):
    items: list[RepairedItem] = []


class Verdict(_Loose):
    id: str
    verdict: Literal["supported", "repairable", "unsupported"]
    critique: str = ""
    confidence: float = Field(default=0.5, ge=0, le=1)


class JudgeResult(_Loose):
    verdicts: list[Verdict] = []


class EmailDraft(_Loose):
    subject: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=3)


class PairJudgement(_Loose):
    same: bool


# ---- API payloads -----------------------------------------------------------
class ItemIn(BaseModel):
    id: str
    task: str = Field(min_length=1, max_length=300)
    owner: str = "Unassigned"
    deadline_text: Optional[str] = None
    deadline: Optional[str] = None  # ISO date
    quote: str = ""
    speaker: str = ""
    timestamp: str = ""
    turn: int = -1
    confidence: float = 1.0
    status: Literal["verified", "flagged", "rejected"] = "verified"


class DraftIn(BaseModel):
    to: list[str] = []
    subject: str = Field(max_length=300)
    body: str = Field(max_length=20000)
    tone: Literal["formal", "casual"] = "formal"


class SelectedActions(BaseModel):
    email: bool = True
    trello: bool = True
    calendar: bool = True


class ApproveIn(BaseModel):
    items: list[ItemIn] = Field(max_length=100)
    draft: DraftIn
    selected: SelectedActions = SelectedActions()


class TrelloIn(BaseModel):
    api_key: str
    token: str
    list_id: str


# ---- LangGraph state --------------------------------------------------------
class AlignState(TypedDict, total=False):
    meeting: dict            # id, title, date (ISO), attendees [{name,email}], tone, user_id
    turns: list[dict]
    chunks: list[str]
    memory_context: str
    injection: list[dict]
    summary: str
    decisions: list[dict]
    items: list[dict]        # status: pending|verified|flagged|rejected|repair
    iteration: int
    verifier_enabled: bool
    drafts: list[dict]
    approval: dict
    actions: list[dict]
    results: list[dict]
    stats: dict
