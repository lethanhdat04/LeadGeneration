# SignalForge — AI Lead Intelligence

> Turn an ideal customer profile into enriched, qualified B2B leads with three review-ready outreach drafts each.

[![Backend tests](https://img.shields.io/badge/tests-42%20passing-brightgreen)](backend/tests)
[![Coverage](https://img.shields.io/badge/coverage-76%25-brightgreen)](backend/tests)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](backend/pyproject.toml)
[![Next.js](https://img.shields.io/badge/next.js-14-black)](dashboard/package.json)

![SignalForge social preview](dashboard/public/og.png)

| Pipeline and review queue | Lead evidence and email drafts | ICP campaign launcher |
|:-:|:-:|:-:|
| ![Dashboard with campaign progress and stats](docs/screenshots/01-dashboard-hero.png) | ![Lead drawer with reasoning, hooks and three drafts](docs/screenshots/02-lead-drawer.png) | ![Campaign form](docs/screenshots/03-campaign-launcher.png) |

Vietnamese portfolio walkthrough: [docs/PORTFOLIO_GUIDE_VI.md](docs/PORTFOLIO_GUIDE_VI.md).

---

## What it does

You define an ICP in the dashboard. SignalForge gives you back a review queue of qualified leads with three personalized email drafts each.

```
ICP definition  ──►  Apify (LinkedIn)  ──►  Apollo (enrichment)
                                                      │
                       Claude (qualification + drafting)
                                                      │
                                   Postgres ◄─── leads.csv
                                       │
                                   dashboard
```

Launching a campaign from the dashboard (or one POST to `/api/campaigns`) triggers a five-stage async pipeline:

| Stage | What happens | Where |
|---|---|---|
| **A. Scrape** | Pull 50 leads matching the ICP | Apify LinkedIn actor |
| **B. Enrich** | Get email, phone, firmographics, tech stack | Apollo.io |
| **C. Qualify** | Score 1–10, reasoning, hooks, recommended angle | Claude (tool-use) |
| **D. Draft** | 3 email variants per lead with score ≥ 7 | Claude (tool-use) |
| **E. Notify** | CRM-shaped row in DB + Slack summary | Postgres + Slack |

A Next.js dashboard sits on top so you can browse, filter, and approve.

---

## Architecture

```mermaid
flowchart LR
    User[/POST /api/campaigns/] --> API[FastAPI]
    API -->|enqueue| Worker[Pipeline Worker]
    Worker --> Scraper[Apify\nScraperService]
    Scraper --> Raw[(raw_leads)]
    Raw --> Enricher[Apollo\nEnricherService]
    Enricher --> Enriched[(enriched_leads)]
    Enriched --> Qualifier[Claude\nQualifierService]
    Qualifier --> Leads[(leads)]
    Leads -->|score ≥ 7| Writer[Claude\nEmailWriterService]
    Writer --> LeadsUpdate[(leads.email_drafts)]
    Worker --> Notifier[Slack]
    Worker --> Usage[(usage_events)]
    Dashboard[Next.js dashboard] -.GET.-> API
```

Detailed write-up: [ARCHITECTURE.md](ARCHITECTURE.md).

---

## Quick start

### Prerequisites

- Docker with Docker Compose
- GNU Make and Bash (macOS, Linux, or WSL)
- Python 3.11+
- Node.js 18.17–22

### One command demo (recommended)

```bash
git clone <this-repo> lead-pipeline
cd lead-pipeline
make demo
```

That's it. `make demo`:

1. Creates a Python venv and installs backend deps
2. Installs dashboard deps (`npm install`)
3. Starts Postgres in Docker
4. Applies migrations
5. Runs the pipeline with **synthetic data** (Faker + 50-lead JSON fixture). No API keys required.
6. Starts the backend on `:8000` and dashboard on `:3000`
7. Opens `http://localhost:3000` in your browser

The demo is deterministic and makes no requests to Anthropic, Apify, Apollo, or Slack.

Press `Ctrl-C` to tear everything down.

### Manual setup

```bash
# 1. Backend
make backend-install
make db-up
make migrate

# 2. Pipeline (one demo run)
make run-pipeline-demo

# 3. Servers (in two shells)
make backend
make dashboard
```

### Production-mode setup

Copy `.env.example` to `.env` and fill in:
- `ANTHROPIC_API_KEY`
- `APIFY_API_TOKEN`
- `APOLLO_API_KEY`
- `SLACK_WEBHOOK_URL` (optional)
- `DATABASE_URL` (Supabase or your own Postgres)
- `CORS_ORIGINS` (comma-separated dashboard origins)
- `NEXT_PUBLIC_API_BASE_URL` and `NEXT_PUBLIC_APP_URL` for the dashboard

Then run:

```bash
DEMO_MODE=false make backend
```

---

## API examples

### Kick off a campaign

```bash
curl -X POST http://localhost:8000/api/campaigns \
  -H 'content-type: application/json' \
  -d '{
    "name": "SaaS CTOs Q1 2026",
    "target_roles": ["CTO", "VP Engineering"],
    "company_size": "10-50",
    "industries": ["SaaS", "DevTools"],
    "geography": ["United States"],
    "signals": ["recently raised Series A", "hiring engineers"],
    "lead_count": 50
  }'
```

Returns immediately with `status: pending`; the pipeline runs as a background task.

### Browse leads

```bash
# all leads with score ≥ 8
curl 'http://localhost:8000/api/leads?min_score=8'

# one lead with full enrichment + drafts
curl 'http://localhost:8000/api/leads/<lead-id>'
```

### Approve and export

```bash
curl -X POST http://localhost:8000/api/leads/<id>/approve
curl -X POST http://localhost:8000/api/leads/<id>/sent

# one lead, including all three draft variants
curl 'http://localhost:8000/api/leads.csv?lead_id=<lead-id>' -o lead.csv

# the current review queue
curl 'http://localhost:8000/api/leads.csv?campaign_id=<campaign-id>&min_score=7&status=ready_for_review' -o leads.csv
```

Lead transitions are guarded: only `ready_for_review → approved → sent` is accepted.

### Cost telemetry

```bash
curl http://localhost:8000/api/usage
```
```json
{
  "total_events": 134,
  "total_input_tokens": 42_910,
  "total_output_tokens": 18_204,
  "total_cost_usd": 0.4019,
  "by_stage": {
    "qualify":     {"events": 50, "input_tokens": 26_000, ...},
    "email_draft": {"events": 84, "input_tokens": 16_910, ...}
  }
}
```

Full OpenAPI spec at `http://localhost:8000/docs` once the backend is up.

---

## Dashboard tour

| View | What it shows |
|---|---|
| Campaign launcher | Create an ICP campaign without curl or hand-written JSON |
| Pipeline progress | Queued → find → enrich → score → draft → ready, refreshed automatically |
| Stats row | Visible leads · qualified (≥7) · email drafts · average score · AI cost |
| Score distribution | Bucketed bar chart (1–2 / 3–4 / 5–6 / 7–8 / 9–10) |
| Filters | Campaign · min score · max score · status |
| Leads table | Name · title · company · score · status · drafts |
| Lead drawer | Contact + company + hooks; reasoning; copyable drafts; guarded approve/sent actions; single-lead CSV export |

---

## Tech stack

**Backend** — Python 3.11 · FastAPI · Pydantic v2 · asyncpg · Anthropic SDK · Apify Python client · Apollo.io HTTP API · structlog · tenacity · pytest

**Dashboard** — Next.js 14 (App Router) · React 18 · TypeScript · Tailwind CSS · shadcn/ui · Recharts · lucide-react

**Infra** — Postgres 16 · Docker Compose · Railway-ready (`railway.toml`, multi-stage `Dockerfile`)

---

## Repository layout

```
lead-pipeline/
├── README.md                     # this file
├── ARCHITECTURE.md               # case-study write-up
├── Makefile                      # operator commands (start with `make help`)
├── docker-compose.yml            # Postgres + optional backend
├── Dockerfile                    # backend container (multi-stage)
├── railway.toml                  # Railway deploy config
├── scripts/
│   └── demo.sh                   # one-shot demo bootstrap
├── backend/
│   ├── pyproject.toml
│   ├── fixtures/
│   │   └── linkedin_leads.json   # 50 deterministic fake leads
│   ├── src/
│   │   ├── main.py               # FastAPI app
│   │   ├── cli.py                # operator CLI (typer)
│   │   ├── config.py             # settings via pydantic-settings
│   │   ├── models/               # Pydantic schemas
│   │   ├── services/
│   │   │   ├── scraper.py        # Apify integration
│   │   │   ├── enricher.py       # Apollo integration
│   │   │   ├── qualifier.py      # Claude tool-use scoring
│   │   │   ├── email_writer.py   # Claude tool-use drafting
│   │   │   ├── notifier.py       # Slack webhook
│   │   │   └── _claude.py        # shared Anthropic client + cost
│   │   ├── db/
│   │   │   ├── client.py         # asyncpg pool
│   │   │   ├── repository.py     # data-access layer
│   │   │   └── migrations/       # SQL files
│   │   ├── workers/
│   │   │   └── pipeline.py       # orchestrator
│   │   └── utils/                # logging / retry / cost
│   └── tests/                    # 42 tests, 76% coverage
├── dashboard/                    # Next.js 14 app
│   ├── app/                      # App Router pages
│   ├── components/               # shadcn-style UI primitives
│   ├── lib/                      # API client + types
│   └── public/og.png             # portfolio/social sharing card
├── docs/
│   └── PORTFOLIO_GUIDE_VI.md     # Vietnamese demo + interview guide
└── workflow.json                 # n8n-equivalent for non-technical clients
```

---

## Development

```bash
make test            # backend tests + coverage
make lint            # ruff
make typecheck       # mypy strict
make format          # ruff format

cd dashboard
npm run typecheck
npm run lint
npm run build
```

---

## Deploying

### Railway (one click)

```bash
railway up
```

`railway.toml` provisions Postgres + a FastAPI service from the included `Dockerfile`. Deploy the dashboard separately on Vercel. Set `NEXT_PUBLIC_API_BASE_URL` to the Railway API, `NEXT_PUBLIC_APP_URL` to the Vercel URL, and add that URL to the API's `CORS_ORIGINS`.

### Docker Compose (full stack locally)

```bash
docker compose --profile full up
```

---

## Project goals

This was built as a portfolio project for an Upwork freelance profile. Beyond "does it work," the goals were:

- **Realistic at scale**: async everywhere, retries with exponential-jitter, semaphore-gated Claude concurrency, per-call token + cost telemetry.
- **Demo-able**: `make demo` runs the full pipeline with no API keys, no manual seeding, no setup beyond Docker.
- **Reviewable**: typed Python (Pydantic + mypy strict), repository-pattern SQL, structured logging with correlation IDs, 42 tests at 76% coverage.
- **Replaceable parts**: every external integration (Apify, Apollo, Claude, Slack) lives behind a service class, so swapping a vendor is one file.

If you're reading this on GitHub: thanks for taking a look. Open an issue or DM me if you'd like to chat about the design choices in [ARCHITECTURE.md](ARCHITECTURE.md).
