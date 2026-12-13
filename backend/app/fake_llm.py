"""Deterministic stand-in for the LLM, used by unit tests and `run_eval.py --mock`.

It extracts 'I'll / I will ...' commitments with regexes. It exists to test the *pipeline*
(grounding, repair loop, routing, harness plumbing), not to measure model quality.
"""
import re

from .schemas import (EmailDraft, ExtractionResult, JudgeResult, PairJudgement, RepairBatch, RawDecision, RawItem,
                      RepairedItem, Verdict)

_LINE = re.compile(r"^\[(.*?)\] (.+?): (.*)$", re.M)
_COMMIT = re.compile(r"\b(i'll|i will|i can take|i'm going to|i am going to)\b", re.I)
_DEADLINE = re.compile(r"\b(?:by|before|on|for)\s+((?:next\s+)?(?:monday|tuesday|wednesday|thursday|friday|tomorrow|"
                       r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2}|end of (?:the )?(?:week|month)))", re.I)


class FakeLLM:
    def __init__(self, hallucinate: bool = False, wrong_owner_first: bool = False, always_unsupported: bool = False):
        self.hallucinate, self.wrong_owner_first, self.always_unsupported = hallucinate, wrong_owner_first, always_unsupported
        self.calls: list[str] = []
        self._repaired = False

    def configured(self, provider: str) -> bool:
        return True

    def embed(self, text: str):
        return None

    def generate_json(self, node, system, user, schema):
        self.calls.append(node)
        if node == "extract":
            items = []
            for ts, speaker, text in _LINE.findall(user):
                for sentence in re.split(r"(?<=[.!?])\s+", text):
                    if _COMMIT.search(sentence):
                        d = _DEADLINE.search(sentence)
                        items.append(RawItem(task=re.sub(r"^(i'll|i will|i can take|i'm going to)\s+", "", sentence.strip(".! "), flags=re.I),
                                             owner=speaker, deadline_text=d.group(1) if d else None,
                                             quote=sentence.strip(), confidence=0.9))
            if self.wrong_owner_first and items:
                items[0].owner = "Unknown"
            if self.hallucinate:
                items.append(RawItem(task="Migrate the billing service to Kubernetes", owner="Unknown",
                                     quote="We agreed to migrate the billing service to Kubernetes", confidence=0.8))
            return ExtractionResult(summary="Fake summary of the meeting.",
                                    decisions=[RawDecision(text="Fake decision", quote="")], items=items)
        if node == "repair":
            ids = re.findall(r'"id":\s*"([^"]+)"', user)
            out = []
            for i in ids:
                # fix the owner by trusting the speaker named in the quote context
                m = re.search(r'"id":\s*"%s".*?"speaker":\s*"([^"]*)"' % re.escape(i), user, re.S)
                out.append(RepairedItem(id=i, owner=m.group(1) if m and m.group(1) else None, confidence=0.85,
                                        drop=not (m and m.group(1))))
            return RepairBatch(items=out)
        if node == "judge":
            ids = re.findall(r'"id":\s*"([^"]+)"', user)
            verdicts = []
            for i in ids:
                m = re.search(r'"id":\s*"%s".*?"owner":\s*"([^"]*)"' % re.escape(i), user, re.S)
                owner = m.group(1) if m else ""
                if self.always_unsupported:
                    verdicts.append(Verdict(id=i, verdict="unsupported", critique="not a commitment"))
                elif owner in ("Unassigned", ""):
                    verdicts.append(Verdict(id=i, verdict="repairable", critique="Owner unclear; use the speaker of the quote.", confidence=0.5))
                else:
                    verdicts.append(Verdict(id=i, verdict="supported", confidence=0.9))
            return JudgeResult(verdicts=verdicts)
        if node == "draft":
            return EmailDraft(subject="Recap and action items", body="Hi team,\n\nHere are the action items.\n\nThanks")
        if node == "pair":
            return PairJudgement(same=False)
        raise ValueError(f"FakeLLM: unknown node {node}")
