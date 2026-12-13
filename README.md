# Align

**Turn a meeting transcript into verified action items and follow-up emails. Nothing is sent until a human approves it.**

Live demo: `<your Vercel URL>` · API: `<your Render URL>`

Most meeting-notes AI tools produce confident action items that nobody checked. Align treats model output as a claim that must be proven: every task carries a verbatim quote from the transcript, an independent verifier checks it, and a human approves before any side effect.

```
React UI ──SSE──▶ FastAPI ──▶ LangGraph ──▶ Supabase Postgres (+ pgvector, checkpoints)

ingest → extract → verify ──┬─ repairable items → back to extract (max 3 rounds)
                            └─ draft → human approval (interrupt) → execute (Gmail / Calendar / Trello)
```

## What it does

1. Upload or paste a transcript (.txt, .vtt, .srt or audio).
2. Watch the agents work live (extract → verify → draft).
3. Review every task next to its exact source quote. Edit, approve or reject.
4. Approve once. Align sends the recap and creates the tasks and calendar events.

## Architecture

**Agents (LangGraph state machine)**
- **Extractor:** emits Pydantic-validated JSON with a verbatim quote per item, chunks long transcripts, merges and de-duplicates, and resolves "by Tuesday" into real dates.
- **Verifier:** checks each item against a span in the transcript (deterministic grounding, then an LLM judge). Unsupported items are dropped. Repairable items loop back to the extractor with a critique, capped at 3 iterations.
- **Action agent:** drafts the recap email and prepares Gmail, Calendar and Trello actions.
- **Human-in-the-loop interrupt:** the graph pauses before `execute`, so no side effect runs without approval.

**State and memory**
- Every node is checkpointed to Postgres, so runs survive crashes and rate limits, and an approval pause can last days.
- Long-term memory uses pgvector to retrieve related past meetings as extraction context.
- A scheduled job emails owners their overdue tasks weekly.

**Reliability**
- Gemini → Groq → Ollama fallback chain with retries, backoff, hard timeouts and a max step count.
- Prompt-injection defense: the transcript is treated as untrusted data, outputs are schema-validated and no tool call runs without approval.
- Ambiguous owners become "Unassigned" and are flagged, never guessed.

**Observability**
- Every run is traced in Langfuse with tokens, latency and cost per node.

## Tech stack

| Layer | Tools |
|---|---|
| Orchestration | LangGraph (conditional edges, checkpointing, interrupts) |
| Contracts | Pydantic v2 structured outputs |
| API | FastAPI, Server-Sent Events |
| Models | Gemini, Groq, Ollama |
| Data | Supabase Postgres, pgvector, Supabase Auth |
| Frontend | React 18, Vite, Tailwind, React Router |
| Observability | Langfuse |
| Quality | pytest, GitHub Actions, eval harness |
| Hosting | Render (API), Vercel (UI), Supabase (database) |

## Evaluation harness

A labeled set of transcripts with gold action items, owners and deadlines. The harness runs the full graph with the verifier on and off and measures precision, recall, owner accuracy, deadline accuracy, hallucination rate (items with no supporting span), cost per run and p95 latency.

- Fuzzy matching on task text, with an LLM judge for borderline pairs, defines true positives.
- Failure means a hallucinated item or a wrong owner.
- It runs in CI on every prompt, model or graph change and blocks merges that regress.

| Metric | Verifier off | Verifier on |
|---|---|---|
| Precision | – | – |
| Recall | – | – |
| Owner accuracy | – | – |
| Hallucination rate | – | – |
| Cost per run | – | – |
| p95 latency | – | – |

## Key design decisions

- **Separate verifier, not a better prompt:** an independent check catches fabricated items that a model tends to approve in its own output. The eval ablation quantifies the cost.
- **Flag instead of silently drop:** real but unclear items go to the user, because a wrong owner is worse than a missing task.
- **Interrupt before side effects:** the graph pauses at a checkpoint instead of blocking a request, so approval can take days and survives restarts.
- **Plain HTTPS to model providers:** there are no vendor SDKs to pin, and fallback takes a few lines.

## Run it

```bash
cp .env.example .env            # add GEMINI_API_KEY (or GROQ_API_KEY)
cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload
cd frontend && npm install && npm run dev
```

Or `docker compose up --build`. Tests: `cd backend && pytest`. Evals: `python evals/run_eval.py`.

## Project layout

```
backend/app/   graph.py, agents/, guardrails.py, llm.py, tracing.py, runner.py, integrations/, memory.py
evals/         dataset, metrics, run_eval.py, thresholds
frontend/src/  pages for new meeting, live run, review, send, history, settings and metrics
supabase/      schema.sql
```
