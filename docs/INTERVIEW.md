# Align: architecture write-up (answers map to real files)

> Fill every `[X]` from `evals/results/latest.json` after a real eval run. Do not quote numbers you haven't measured.

## 1. System architected end to end
Align is a multi-agent system that converts meeting transcripts into verified action items and follow-up emails. A LangGraph state machine (`backend/app/graph.py`) runs an extractor, a verifier and an action agent. The extractor emits Pydantic-validated JSON (`schemas.py`); the verifier checks each item against a span in the transcript (`agents/verifier.py`). Unsupported items are dropped, and repairable items loop back to the extractor with the verifier's critique, capped at 3 rounds. The action agent drafts the email; Gmail, Calendar and Trello calls (`integrations/`) run only in the `execute` node, after a human-in-the-loop `interrupt` that gates every side effect. It deploys as FastAPI on Render with a React frontend, and every run is traced in Langfuse with cost and latency per node (`tracing.py`).

## 2. Frameworks and stacks
LangGraph for the stateful graph, conditional edges, checkpointing and interrupts. Pydantic v2 for schema-enforced outputs. FastAPI with SSE for streaming agent progress to the UI (`events.py`, `main.py`). Langfuse for per-node tracing. Gemini and Groq as primary and fallback models, Ollama as last resort (`llm.py`). Supabase Postgres and pgvector for persistence and retrieval (`db.py`, `memory.py`). GitHub Actions for CI and eval gating (`.github/workflows/ci.yml`).

## 3. Evaluation harness (`evals/`)
A labeled set of [X] transcripts with gold action items, owners and deadlines. `run_eval.py` runs the full graph with the verifier on and off and measures precision, recall, owner accuracy, deadline accuracy, hallucination rate (items with no supporting span), cost per run and p95 latency, with Wilson confidence intervals. Fuzzy matching on task text defines true positives, with an LLM judge for borderline pairs. Failure means a hallucinated item or a wrong owner. It runs in CI and blocks merges that breach `thresholds.json` or regress against `baseline.json`. Result: the verifier loop cut hallucinations from [X]% to [X]% for [X]% more cost.

## 4. Failure modes and mitigations
- **Hallucinated commitments:** every item needs a verbatim quote; deterministic grounding plus an LLM judge; low-confidence items are flagged for the user.
- **Owner misattribution:** attendee list in context, `match_owner` never guesses (ambiguous first names become "Unassigned" and are flagged).
- **Prompt injection through transcripts:** random-delimiter wrapping, injection scan with a visible warning, strict schemas, the model never calls tools, and side effects need approval.
- **Provider failures and rate limits:** retries with backoff, fallback chain, per-call timeouts, a step limit, and a template email if every model is down.
- **Long transcripts:** turn-aware chunking with overlap, then merge and de-duplicate.
- **Forged approvals:** the API rejects item ids that did not come from the run, and `execute` only acts on items with status `verified`.

## 5. Memory and state
Run state (transcript turns, items, critiques, iteration, drafts) is checkpointed after every node by LangGraph's Postgres checkpointer (SQLite locally), so runs resume after crashes and an approval pause can last days without holding a process open. Long-term memory stores embeddings of past meeting summaries in Postgres with pgvector and retrieves the closest ones as extractor context (`memory.py`). A scheduled GitHub Action calls `/internal/digest` weekly to email overdue tasks.
