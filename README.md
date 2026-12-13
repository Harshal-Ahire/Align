# Align

Turn a meeting transcript into **verified** decisions, action items, owners, deadlines and a follow-up email.
Nothing is sent or created until you approve it.

```
React UI ──SSE──▶ FastAPI ──▶ LangGraph ──▶ Supabase Postgres (+ pgvector, checkpoints)
                              │
   ingest → extract → verify ─┬─ repairable items & rounds left → back to extract (max 3)
                              └─ draft → ⏸ approval (interrupt) → execute (Gmail / Calendar / Trello)
```

| Layer | Choice (all free tier) |
|---|---|
| Frontend | React 18, Vite, Tailwind (tokens from the approved UI), React Router |
| API | FastAPI, Server-Sent Events for live agent progress |
| Agents | LangGraph (conditional edges, Postgres/SQLite checkpointer, `interrupt`), Pydantic v2 contracts |
| Models | Gemini → Groq → Ollama fallback chain with retries, timeouts, JSON validation |
| Data | Supabase Postgres, pgvector memory, Supabase Auth (Google / magic link) |
| Observability | Langfuse (REST ingestion): span per node, generation per LLM call, tokens, latency |
| Quality | pytest, offline FakeLLM, eval harness with regression gate, GitHub Actions |

## What each part does

- **Extractor**: chunks long transcripts, extracts decisions/items as Pydantic-validated JSON with a *verbatim quote* per item, resolves "by Tuesday" using the meeting date, merges and de-duplicates across chunks.
- **Verifier**: (1) deterministic grounding: the quote must exist in a transcript turn (fuzzy ≥ 0.85); (2) LLM judge: does the quote really commit this owner? Outcomes: verified, flagged (human look), rejected, or sent back to the extractor with a critique. Capped at 3 rounds.
- **Action agent**: drafts the recap (falls back to a template if every model is down). Side effects run only in `execute`, after the approval interrupt, and only for items you approved.
- **Guardrails**: transcript is wrapped in a random delimiter and treated as data; injection-like lines raise a warning; outputs are schema-validated; the LLM never calls tools; hard timeouts, retries, model fallback, step limit.
- **Memory/state**: every node is checkpointed; an approval pause can last days and survives restarts. Past meeting summaries are embedded (pgvector on Postgres) and fed back as context.

## Run it locally

Needs Python 3.12, Node 20+, and one free LLM key ([Gemini](https://aistudio.google.com/apikey) or [Groq](https://console.groq.com)).

```bash
cp .env.example .env            # set GEMINI_API_KEY (or GROQ_API_KEY)
cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload      # :8000, SQLite, no auth
cd frontend && cp .env.example .env && npm install && npm run dev                   # :5173, demo mode
```

Or `docker compose up --build` (Postgres + pgvector included).

Without Gmail/Calendar/Trello connected, approved actions are **previewed only** ("dry run"), so you can demo the whole flow safely.

## Deploy for free

1. **Supabase**: create a project, run `supabase/schema.sql`, copy the **Session pooler** connection string (works over IPv4) into `DATABASE_URL`, enable Google/email auth, and set `SUPABASE_URL` (and `SUPABASE_JWT_SECRET` if your project uses the legacy HS256 secret).
2. **Render** (API): New → Blueprint → this repo (`render.yaml`). Fill the env vars. Generate `ENCRYPTION_KEY` with the command in `.env.example`.
3. **Vercel** (UI): root directory `frontend`, env `VITE_API_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`. Add the Vercel URL to the API's `CORS_ORIGINS` and `FRONTEND_URL`.
4. **Google OAuth** (optional): create an OAuth client with scopes `gmail.send` and `calendar.events`; redirect URI = `GOOGLE_REDIRECT_URI`.
5. **Langfuse** (optional): add the keys and every run is traced.
6. **GitHub secrets**: `GEMINI_API_KEY`/`GROQ_API_KEY` (eval gate), `API_URL` + `DIGEST_SECRET` (weekly overdue digest).

## Evaluate it

```bash
python evals/run_eval.py --mock              # plumbing check with a fake LLM (no keys)
python evals/run_eval.py --update-baseline   # first real run
python evals/run_eval.py --enforce           # CI gate: thresholds.json + regression vs baseline.json
```

It runs the full graph with the verifier ON and OFF and reports precision, recall, owner and deadline accuracy, hallucination rate (items with no supporting span), cost per run and p95 latency, with 95% confidence intervals. The Metrics page shows the latest real run and shows nothing until you have one.
Only 3 seed transcripts ship with the repo; **add 30-50** (see `evals/README.md`) before quoting any number.

## Known limits (be upfront about these)

- **Not yet run end to end.** The pure logic (parsing, grounding, dates, metrics, encryption) and the frontend bundle were checked offline. The LangGraph pipeline, API tests, live model calls, Gmail/Calendar/Trello, Langfuse and pgvector need `pip install` plus your keys: run `pytest` first, then one real meeting.
- Render's free tier sleeps and runs a single instance: the SSE event bus is in-process, and a run interrupted by a restart must be re-submitted (its checkpoint is kept, but there is no auto-resume).
- Google OAuth in "Testing" mode limits users and expires refresh tokens after 7 days.
- Audio uploads use Groq Whisper, which has no speaker labels, so owners will be flagged for review.
- Multi-chunk summaries are concatenated, not re-summarized.

See `docs/INTERVIEW.md` for the architecture write-up.
