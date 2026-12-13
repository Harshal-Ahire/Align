"""Run the full Align graph on every labeled transcript, with the verifier ON and OFF, and score the output.

  python evals/run_eval.py --mock                 # offline plumbing check with a deterministic fake LLM
  python evals/run_eval.py --enforce              # real models (needs API keys); exit 1 if thresholds/baseline regress
  python evals/run_eval.py --update-baseline      # record current verifier-ON metrics as the regression baseline
"""
import argparse
import glob
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "backend"))
sys.path.insert(0, HERE)

from metrics import aggregate, check_thresholds, score_example  # noqa: E402


def load_dataset(path: str) -> list[dict]:
    return [json.load(open(p)) for p in sorted(glob.glob(os.path.join(path, "*.json")))]


def run_graph(example: dict, verifier: bool):
    from langgraph.checkpoint.memory import MemorySaver
    from app.graph import build_graph
    from app.guardrails import match_owner  # noqa: F401
    from app.main import _attendees
    from app.transcript import parse_transcript, speakers

    turns = parse_transcript(example["transcript"])
    people = _attendees(example["attendees"], speakers(turns))
    state = {"meeting": {"id": example["id"], "user_id": "eval", "title": example["title"], "date": example["date"],
                         "attendees": people, "tone": "formal"},
             "turns": turns, "verifier_enabled": verifier, "stats": {}}
    g = build_graph(MemorySaver())
    cfg = {"configurable": {"thread_id": f"eval-{example['id']}-{verifier}"}, "recursion_limit": 40}
    t0 = time.time()
    g.invoke(state, cfg)  # stops at the approval interrupt: that is the system's final output
    wall = time.time() - t0
    st = g.get_state(cfg).values
    cost = sum(v["cost"] for v in st.get("stats", {}).values())
    preds = [i for i in st["items"] if i["status"] in ("verified", "flagged")]
    return preds, turns, cost, wall, st


def evaluate(dataset: list[dict], verifier: bool, judge) -> dict:
    scores, costs, lats, details = [], [], [], []
    for ex in dataset:
        preds, turns, cost, wall, st = run_graph(ex, verifier)
        sc = score_example(preds, ex["gold"], turns, judge)
        scores.append(sc), costs.append(cost), lats.append(wall)
        details.append({"id": ex["id"], **sc, "rejected": sum(i["status"] == "rejected" for i in st["items"]),
                        "repair_rounds": st.get("iteration", 0)})
    return {**aggregate(scores, costs, lats), "per_example": details}


def pair_judge():
    from app.llm import get_llm
    from app.schemas import PairJudgement

    def judge(p, g):
        try:
            r = get_llm().generate_json("pair", "Decide if two task descriptions describe the same action item. Return {\"same\": true|false}.",
                                        f"A: {p['task']}\nB: {g['task']}", PairJudgement)
            return r.same
        except Exception:
            return False
    return judge


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default=os.path.join(HERE, "dataset"))
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--enforce", action="store_true")
    ap.add_argument("--update-baseline", action="store_true")
    args = ap.parse_args()

    from app import llm as llm_mod
    from app.config import settings
    if args.mock:
        from app.fake_llm import FakeLLM
        llm_mod.set_llm(FakeLLM(hallucinate=True))
    elif not any(llm_mod.get_llm().configured(p) for p in settings().llm_providers):
        print("No LLM provider configured. Set GEMINI_API_KEY / GROQ_API_KEY / OLLAMA_URL, or pass --mock.")
        return 2

    dataset = load_dataset(args.dataset)
    judge = pair_judge() if not args.mock else None
    on, off = evaluate(dataset, True, judge), evaluate(dataset, False, judge)
    pct = lambda a, b: round((a - b) / b * 100, 1) if b else None  # noqa: E731
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(), "mock": args.mock,
        "commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip() or None,
        "providers": [] if args.mock else [p for p in settings().llm_providers if llm_mod.get_llm().configured(p)],
        "verifier_on": on, "verifier_off": off,
        "delta": {"hallucination_rate_pp": round((on["hallucination_rate"] - off["hallucination_rate"]) * 100, 1),
                  "precision_pp": round((on["precision"] - off["precision"]) * 100, 1),
                  "recall_pp": round((on["recall"] - off["recall"]) * 100, 1),
                  "cost_pct": pct(on["cost_per_run"], off["cost_per_run"]), "latency_pct": pct(on["p95_latency_s"], off["p95_latency_s"])},
    }
    results_dir = os.path.join(HERE, "results")
    os.makedirs(results_dir, exist_ok=True)
    path = os.path.join(results_dir, "latest.mock.json" if args.mock else "latest.json")
    json.dump(out, open(path, "w"), indent=2)
    print(json.dumps({k: out[k] for k in ("mock", "delta")}, indent=2))
    for name, r in (("verifier ON", on), ("verifier OFF", off)):
        print(f"{name:13} precision={r['precision']:.3f} recall={r['recall']:.3f} owner={r['owner_accuracy']:.3f} "
              f"deadline={r['deadline_accuracy']:.3f} halluc={r['hallucination_rate']:.3f} cost=${r['cost_per_run']:.4f} p95={r['p95_latency_s']}s")

    base_path = os.path.join(HERE, "baseline.json")
    if args.update_baseline and not args.mock:
        json.dump({k: on[k] for k in ("precision", "recall", "owner_accuracy", "hallucination_rate")}, open(base_path, "w"), indent=2)
        print("Baseline updated.")
    if args.enforce and not args.mock:
        thresholds = json.load(open(os.path.join(HERE, "thresholds.json")))
        baseline = json.load(open(base_path)) if os.path.exists(base_path) else None
        fails = check_thresholds(on, thresholds, baseline)
        for f in fails:
            print("FAIL:", f)
        return 1 if fails else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
