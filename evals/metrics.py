"""Eval metrics. Standard library only (plus app.guardrails, also stdlib).

True positive  = predicted item matches a gold item: task-text similarity >= HI, or in [LO, HI) and an LLM judge says "same".
Hallucination  = predicted item whose quote cannot be found in the transcript (no supporting span).
Owner accuracy / deadline accuracy are measured over true positives (deadline: only where gold has one).
"""
import math
from difflib import SequenceMatcher

from app.guardrails import ground_quote, norm

HI, LO = 0.75, 0.50
GROUND_MIN = 0.85


def task_sim(a: str, b: str) -> float:
    na, nb = norm(a), norm(b)
    ratio = SequenceMatcher(None, na, nb).ratio()
    ta, tb = set(na.split()), set(nb.split())
    jac = len(ta & tb) / len(ta | tb) if ta | tb else 0.0
    return 0.5 * ratio + 0.5 * jac


def same_person(a: str, b: str) -> bool:
    a, b = norm(a), norm(b)
    return bool(a) and bool(b) and (a == b or a.split()[0] == b.split()[0] and "unassigned" not in (a, b))


def match_items(pred: list[dict], gold: list[dict], judge=None) -> list[tuple[int, int]]:
    pairs = sorted(((task_sim(p["task"], g["task"]), pi, gi) for pi, p in enumerate(pred) for gi, g in enumerate(gold)), reverse=True)
    used_p, used_g, out = set(), set(), []
    for sim, pi, gi in pairs:
        if pi in used_p or gi in used_g or sim < LO:
            continue
        if sim >= HI or (judge is not None and judge(pred[pi], gold[gi])):
            used_p.add(pi), used_g.add(gi)
            out.append((pi, gi))
    return out


def score_example(pred: list[dict], gold: list[dict], turns: list[dict], judge=None) -> dict:
    m = match_items(pred, gold, judge)
    tp = len(m)
    owner_ok = sum(same_person(pred[p]["owner"], gold[g]["owner"]) for p, g in m)
    dl_total = sum(1 for _, g in m if gold[g].get("deadline"))
    dl_ok = sum(1 for p, g in m if gold[g].get("deadline") and pred[p].get("deadline") == gold[g]["deadline"])
    hallucinated = sum(1 for p in pred if ground_quote(p.get("quote", ""), turns).score < GROUND_MIN)
    return {"tp": tp, "fp": len(pred) - tp, "fn": len(gold) - tp, "pred": len(pred), "gold": len(gold),
            "owner_ok": owner_ok, "deadline_total": dl_total, "deadline_ok": dl_ok, "hallucinated": hallucinated}


def percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    v = sorted(values)
    return v[max(0, math.ceil(q * len(v)) - 1)]


def wilson(k: int, n: int, z: float = 1.96) -> list[float]:
    """95% Wilson interval for a proportion k/n, so small test sets are reported honestly."""
    if n == 0:
        return [0.0, 0.0]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 3), round(min(1, c + h), 3)]


def aggregate(scores: list[dict], costs: list[float], latencies: list[float]) -> dict:
    s = {k: sum(x[k] for x in scores) for k in scores[0]} if scores else {}
    div = lambda a, b: round(a / b, 4) if b else 0.0  # noqa: E731
    return {
        "n_transcripts": len(scores), "n_gold": s.get("gold", 0), "n_pred": s.get("pred", 0),
        "precision": div(s.get("tp", 0), s.get("pred", 0)), "recall": div(s.get("tp", 0), s.get("gold", 0)),
        "owner_accuracy": div(s.get("owner_ok", 0), s.get("tp", 0)),
        "deadline_accuracy": div(s.get("deadline_ok", 0), s.get("deadline_total", 0)),
        "hallucination_rate": div(s.get("hallucinated", 0), s.get("pred", 0)),
        "ci95": {"precision": wilson(s.get("tp", 0), s.get("pred", 0)), "recall": wilson(s.get("tp", 0), s.get("gold", 0)),
                 "hallucination_rate": wilson(s.get("hallucinated", 0), s.get("pred", 0))},
        "cost_per_run": round(sum(costs) / len(costs), 6) if costs else 0.0,
        "p95_latency_s": round(percentile(latencies, 0.95), 2),
    }


def check_thresholds(res: dict, thresholds: dict, baseline: dict | None) -> list[str]:
    """Return human-readable failures; empty list means the run passes."""
    fails = []
    for key, name in (("min_precision", "precision"), ("min_recall", "recall"), ("min_owner_accuracy", "owner_accuracy"),
                      ("min_deadline_accuracy", "deadline_accuracy")):
        if key in thresholds and res[name] < thresholds[key]:
            fails.append(f"{name} {res[name]:.3f} is below the minimum {thresholds[key]}")
    if "max_hallucination_rate" in thresholds and res["hallucination_rate"] > thresholds["max_hallucination_rate"]:
        fails.append(f"hallucination_rate {res['hallucination_rate']:.3f} is above the maximum {thresholds['max_hallucination_rate']}")
    if baseline:
        tol = thresholds.get("regression_tolerance", {})
        for name in ("precision", "recall", "owner_accuracy"):
            if res[name] < baseline[name] - tol.get(name, 0.02):
                fails.append(f"{name} regressed: {res[name]:.3f} vs baseline {baseline[name]:.3f}")
        if res["hallucination_rate"] > baseline["hallucination_rate"] + tol.get("hallucination_rate", 0.01):
            fails.append(f"hallucination_rate regressed: {res['hallucination_rate']:.3f} vs baseline {baseline['hallucination_rate']:.3f}")
    return fails
