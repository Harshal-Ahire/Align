# Align evals

`dataset/*.json` holds labeled transcripts: `transcript`, `attendees`, and `gold` items (task, owner, deadline, quote).
It ships with **3 seed examples** so the harness runs on day one. Real results need **30-50 transcripts**:
add files in the same format (mix clean meetings with messy ones: hypotheticals, vague owners, pronouns, interruptions).

```bash
python evals/run_eval.py --mock            # offline: tests the harness plumbing, NOT model quality
python evals/run_eval.py --update-baseline # first real run: records the regression baseline
python evals/run_eval.py --enforce         # CI: fails on threshold breach or regression vs baseline.json
```

Mock runs write `results/latest.mock.json`. Only real runs write `results/latest.json`, which the Metrics page shows.
Until you run it with real keys, the Metrics page says "No eval results yet" instead of showing numbers.
