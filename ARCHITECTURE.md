# Architecture

A technical deep-dive on SignalForge — what it does, why it is shaped this way, and what would change at scale.

---

## 1. Problem

A B2B sales team running outbound has the same five tasks every week:

1. **Find** prospects matching a particular ICP (titles, industries, signals).
2. **Enrich** each prospect with a real email and firmographics.
3. **Qualify** which prospects are actually worth a personalized touch.
4. **Personalize** the outreach itself, anchored to specific facts about each prospect.
5. **Track** what happened — qualified vs. rejected, sent vs. unsent, cost vs. conversion.

In small teams, this gets stitched together with Notion + Apollo + ChatGPT + a sales rep manually copying and pasting. The seams leak: leads slip, hooks go stale, costs aren't tracked, prompts drift.

This project is the productized version of that workflow: one POST to `/api/campaigns` triggers the full five-stage run, and the output is a CRM-shaped table with email drafts ready for review.

---

## 2. Solution overview

Five stages, async, behind a thin FastAPI surface. Each stage is one service module, swappable. Postgres holds state (so a worker crash doesn't lose work), Claude does the AI lifts (qualification + drafting), and a Next.js dashboard exposes the data for review and approval.

```
┌─────────────┐
│ POST /api/  │
│ campaigns   │
└──────┬──────┘
       │ 202 with status=pending
       ▼
┌─────────────────────────────────────────────────────────────┐
│ Pipeline Worker (asyncio task)                               │
│                                                              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐    │
│  │  Stage A │─►│  Stage B │─►│  Stage C │─►│  Stage D │    │
│  │  Scrape  │  │  Enrich  │  │ Qualify  │  │  Drafts  │    │
│  │  (Apify) │  │ (Apollo) │  │ (Claude) │  │ (Claude) │    │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘    │
│       │              │              │              │        │
│       ▼              ▼              ▼              ▼        │
│   raw_leads    enriched_leads     leads     leads.email_    │
│                                              drafts          │
│                                                              │
│  Stage E: stats + Slack notification                         │
└─────────────────────────────────────────────────────────────┘
```

Status transitions on the campaign row (`pending → scraping → enriching → qualifying → drafting → complete`) let the dashboard poll for progress without us building a websocket layer for the demo.

---

## 3. Why each tech choice

### Python 3.11 + FastAPI + Pydantic v2

This pipeline is IO-bound — every stage waits on an external API. Async Python with a single-process event loop comfortably handles a 50-lead campaign in 30–60 seconds wall-clock. FastAPI gives us type-driven request validation for free; Pydantic v2 is fast enough that we don't worry about validation cost.

Trade-off: Python is the wrong choice for CPU-bound enrichment (sentence-transformers, etc). If we later add embeddings-based clustering, that work goes to a separate worker.

### asyncpg over supabase-py

`supabase-py` is a fine SDK for read-only ad-hoc queries, but it's synchronous. The pipeline fans out across N leads per stage; using a sync DB client would block the event loop. `asyncpg` with a connection pool keeps the hot path non-blocking. We pay the price of writing repository SQL by hand — small price, big upside.

For Supabase deployments, the same SQL runs through the Supabase SQL editor or the supabase CLI. Migrations are plain `*.sql` under `backend/src/db/migrations/`, idempotent with `CREATE ... IF NOT EXISTS`.

### Anthropic Claude (tool-use mode) for both qualification and drafting

Two reasons to pick Claude here:

1. **Tool-use gives us strict JSON for free.** We publish a JSON schema, force the model to "call" the tool, and pull validated arguments back out. No fragile regex parsing of free text, no `JSONDecodeError` retries.
2. **Sonnet 4.5 is the right tier for this work.** Qualification is a low-stakes scoring task; Sonnet hits the ICP-fit reasoning quality we need at ~5x lower cost than Opus. We didn't see a quality jump on Opus that justified the price difference.

Concurrency is gated by a module-level `asyncio.Semaphore` (default 5) so we don't hammer the API past per-org rate limits. Retries use `tenacity`'s `wait_exponential_jitter`.

### Apify for scraping, Apollo for enrichment

Both are pragmatic vendor picks, not religious choices:

- **Apify** owns the LinkedIn scraping problem and ships a maintained actor. Building it ourselves is a quagmire of CAPTCHA, account warming, and regex churn. Pay for it.
- **Apollo** has the best price/coverage tradeoff for B2B email + firmographics in our band. Clearbit has better data but costs ~3x. ZoomInfo costs ~10x and requires an enterprise contract.

Both vendors live behind a service class (`ScraperService`, `EnricherService`) with a demo-mode fallback. Swapping either is one file.

### Postgres + JSONB for the data layer

Five tables, one extension (`pgcrypto` for UUIDs):

| Table | Role |
|---|---|
| `campaigns` | One row per ICP run. `icp` and `stats` are JSONB. |
| `raw_leads` | Stage-A output. `payload` JSONB preserves the full vendor response. |
| `enriched_leads` | Stage-B output. `raw_apollo` JSONB preserves the full Apollo response. |
| `leads` | Canonical CRM-shaped row. `hooks` and `email_drafts` are JSONB arrays. |
| `usage_events` | Per-call token + cost telemetry. |

The deliberate JSONB use is "always keep the raw response." If we later realize Apollo returned a field we ignored, we just write a migration that backfills from the existing JSONB — no re-fetch needed.

### Next.js 14 + shadcn/ui

The dashboard is an operator workspace, not a decorative reporting layer. It launches ICP campaigns, follows each processing stage, filters the review queue, exposes cost telemetry, compares drafts, and applies guarded sales-status transitions. shadcn/ui provides accessible interaction primitives, Tailwind keeps the visual system small, and Recharts handles the score distribution.

We avoid SWR/React Query intentionally at this scale. A small API client plus filter-keyed loading is enough, while a 2.5-second polling loop runs only when at least one campaign is active. Lead approval and sent actions update local state immediately after the API confirms the transition.

### HTTP boundaries and operator safety

- Campaign form input is trimmed, de-duplicated, and validated by Pydantic before work is queued.
- Lead state changes enforce `ready_for_review → approved → sent`; invalid transitions return HTTP 409.
- CSV export supports the current filter set or one explicit lead and includes all three draft variants.
- CORS is configured with an environment-driven allow-list instead of a credentialed wildcard.
- API-launched tasks keep strong references, consume failures after they are recorded, and drain or cancel before the database pool closes during shutdown.

---

## 4. Trade-offs and what would change at scale

### What's good as-is

- **One-process pipeline**: A 50-lead campaign with mocked AI runs quickly and real API calls remain appropriate for freelancer or small-team volume. Shutdown draining prevents the API from closing its DB pool underneath active tasks.
- **Stateless services**: Every service module is a pure function from input to output. The DB is the only state.
- **Cost-per-run visibility**: Every Claude call writes to `usage_events`, with input/output tokens and an estimated cost. `/api/usage` returns aggregates by stage. Operators see "this campaign cost $0.40" before billing closes.

### What would change at 10,000 leads/day

- **Replace `asyncio.create_task` with a real worker**. Currently the FastAPI process runs the pipeline as a background task. At scale we'd push campaigns onto a queue (Redis Streams, SQS, or RQ) and run a separate worker pool. The orchestrator code is already structured to make this trivial: `Pipeline.run` is a pure async function taking `(db, campaign)`.
- **Per-vendor rate limiting**. The Claude semaphore is process-local. Across N workers we'd centralize the rate budget — likely with a Redis-token-bucket.
- **Switch enrichment to batch**. Apollo has a bulk people-match endpoint (200 records per call). At small volumes the per-record latency difference doesn't matter; at scale, batching cuts wall time by ~10x.
- **Move structured logs to OTLP**. structlog → stdout is fine for a demo. In production we'd ship JSON logs to a real store (Datadog, Honeycomb, or self-hosted Loki) keyed on `correlation_id`.
- **Retry with idempotency**. Each stage is currently best-effort: if it fails halfway through the lead list, we mark the campaign FAILED. Mature version: persist per-lead stage state (`raw_leads.status`, etc.) and retry only the failed leads.
- **Email-deliverability checks**. We accept Apollo's email at face value. A real outbound system would run those through a verifier (NeverBounce, Bouncer) before drafts get green-lit.

---

## 5. Cost analysis

Estimated per 1,000 leads, with conservative average-token assumptions.

Token rates are configuration assumptions, not billing guarantees. Verify them against [Anthropic's official pricing page](https://docs.anthropic.com/en/docs/about-claude/pricing) before a production forecast.

### Claude (Sonnet 4.5 list pricing: $3/Mtok in, $15/Mtok out)

| Stage | Calls | Input tokens (avg) | Output tokens (avg) | Cost |
|---|---|---|---|---|
| Qualify | 1,000 | 800 | 250 | $2.40 input + $3.75 output = **$6.15** |
| Email drafts | ~600 (60% pass threshold) | 600 | 600 | $1.08 input + $5.40 output = **$6.48** |
| **Total Claude** | | | | **~$12.60 / 1,000 leads** |

### Apify

LinkedIn Sales Navigator actor: ~$0.20 per 100 leads = **$2.00 / 1,000**.

### Apollo

People-match credits: ~$0.04 per match, sometimes free under existing seat. Assume **$40 / 1,000 leads** at full retail.

### Total per 1,000 leads

| Vendor | Cost |
|---|---|
| Claude | $12.60 |
| Apify | $2.00 |
| Apollo | $40.00 |
| **Total** | **~$54.60** |

That's $0.055 per qualified, fully-drafted lead. For comparison, a junior SDR doing the same work manually runs $0.50–$2 per lead loaded with their fully-burdened hourly cost. The interesting cost lever is enrichment, not Claude.

---

## 6. Decisions explicitly NOT made

A few choices that came up in design that we deliberately deferred:

- **No vector store**. We aren't doing semantic search yet. If we add "find similar leads" or "deduplicate against past contacts," we'll add pgvector — but a column, not a service.
- **No agent-style multi-turn Claude calls**. Each stage is a single Claude call with structured output. Multi-turn would be slower, more expensive, and harder to test without a clear quality benefit at this scope.
- **No real-time progress events**. While work is active, the dashboard polls the campaign, lead, and usage endpoints every 2.5 seconds. Server-sent events would be nicer, but the polling cost is negligible at this scale and the SSE plumbing is not free.
- **No lead deduplication across campaigns**. If the same person shows up in two campaigns, they get two rows. Good enough for the freelance use case; a real CRM integration would dedupe on email.

---

## 7. How to evaluate this

If you're a hiring manager or a client looking at this repo, the things to look at:

- `backend/src/workers/pipeline.py` — the orchestrator. One function per stage, one big `try/except` for failure handling.
- `backend/src/services/qualifier.py` — Claude tool-use done well. Strict JSON schema, calibrated system prompt, fallback heuristic for demo mode.
- `backend/src/services/_claude.py` — shared Anthropic client. Module-level semaphore + tenacity retries + per-call cost accounting.
- `backend/src/db/repository.py` — data-access layer. All SQL in one file, no ORM, no leakage into service code.
- `backend/tests/test_pipeline.py` — the integration test. Walks the entire pipeline end-to-end against the in-memory store.

If anything reads as cargo-cult — feature flags for nothing, abstractions for hypothetical future requirements, retries that mask logic bugs — that's a defect. Open an issue, please.
