# Project: AI Lead Generation & Enrichment Pipeline

> **Implementation status:** The original scope below is complete. The current product also includes a dashboard campaign launcher, automatic progress polling, guarded lead-status transitions, filtered/single-lead CSV export with all three drafts, graceful background-task shutdown, environment-based CORS, and a portfolio social card. See `README.md`, `ARCHITECTURE.md`, and `docs/PORTFOLIO_GUIDE_VI.md` for the maintained documentation.

## Goal
Build a production-ready system that automatically finds, enriches, qualifies, and writes personalized outreach emails for B2B leads. This is a portfolio project for an Upwork freelance profile, so code quality, documentation, and demo-ability matter as much as functionality.

## Tech Stack (use these exactly)
- **Language**: Python 3.11+
- **Framework**: FastAPI for API, Pydantic for data models
- **Database**: Supabase (Postgres) — use `supabase-py` client
- **AI**: Anthropic Claude API (claude-sonnet-4-5) using the official `anthropic` Python SDK
- **Scraping**: Use Apify Python client (assume API token is in env)
- **Enrichment**: Apollo.io API
- **Email infra mock**: don't actually send emails, just generate drafts and store in DB
- **CRM mock**: store qualified leads in a `leads` table with all fields a CRM would have
- **Dashboard**: Simple Next.js app (separate folder `/dashboard`) with shadcn/ui to view leads
- **Deployment-ready**: include Railway config, Dockerfile, .env.example

## Project Structure
```
lead-pipeline/
├── README.md (with screenshots, demo video link placeholder, architecture diagram)
├── ARCHITECTURE.md (detailed technical write-up — this becomes the case study)
├── .env.example
├── docker-compose.yml
├── railway.toml
├── backend/
│   ├── pyproject.toml
│   ├── src/
│   │   ├── main.py (FastAPI app)
│   │   ├── config.py
│   │   ├── models/ (Pydantic models)
│   │   ├── services/
│   │   │   ├── scraper.py (Apify integration)
│   │   │   ├── enricher.py (Apollo integration)
│   │   │   ├── qualifier.py (Claude-based scoring)
│   │   │   ├── email_writer.py (Claude-based personalization)
│   │   │   └── notifier.py (Slack webhook)
│   │   ├── db/
│   │   │   ├── client.py
│   │   │   └── migrations/
│   │   └── workers/
│   │       └── pipeline.py (orchestrator)
│   └── tests/ (pytest, with mocks for external APIs)
├── dashboard/
│   ├── (Next.js 14 app with App Router)
│   └── shows leads table, score distribution chart, email preview drawer
└── workflow.json (optional n8n equivalent for non-technical clients)
```

## Functional Requirements

### 1. Input
A POST endpoint `/api/campaigns` accepts an ICP definition:
```json
{
  "name": "SaaS CTOs Q1 2026",
  "target_roles": ["CTO", "VP Engineering"],
  "company_size": "10-50",
  "industries": ["SaaS", "DevTools"],
  "geography": ["United States"],
  "signals": ["recently raised Series A", "hiring engineers"],
  "lead_count": 50
}
```

### 2. Pipeline Stages
For each campaign, run async:

**Stage A — Scrape**: Use Apify LinkedIn Sales Navigator actor (mock the actor call, but structure code so swapping in real API key works). Save raw leads to `raw_leads` table.

**Stage B — Enrich**: For each raw lead, call Apollo API to get email, company size, funding info, tech stack. Save to `enriched_leads`.

**Stage C — Qualify**: Send each enriched lead to Claude with this scoring rubric:
- Score 1–10 based on ICP fit
- Reasoning (2 sentences)
- Top 3 personalization hooks (e.g., "Just raised $5M Series A from Sequoia", "Posted about scaling team", "Uses competitor X")

Use Claude tool use / structured output with this schema:
```python
class QualificationResult(BaseModel):
    score: int  # 1-10
    reasoning: str
    hooks: list[str]
    recommended_angle: Literal["pain_point", "social_proof", "curiosity", "value_prop"]
```

**Stage D — Email Generation**: Only for leads with score ≥ 7. Generate 3 email variants per lead using different angles. Each email must:
- Reference at least 2 personalization hooks
- Be under 100 words
- End with a soft CTA (15-min call)
- Have a separate subject line

**Stage E — Output**: 
- Save everything to `leads` table with status `ready_for_review`
- Send Slack notification with summary: "Campaign X complete: 50 leads processed, 32 qualified (score≥7), 96 email drafts ready"

### 3. Dashboard (Next.js)
- Table view: lead name, company, score, status, actions
- Filters: by campaign, score range, status
- Click row → drawer showing enrichment data, qualification reasoning, all 3 email drafts side-by-side
- Score distribution chart (recharts)
- Buttons: "Approve & Export to CSV", "Mark as Sent"

## Non-Functional Requirements

### Code Quality
- Type hints everywhere (use Pydantic)
- Async wherever IO-bound
- Retry logic with exponential backoff for all external API calls (use `tenacity`)
- Rate limiting respect for Anthropic API (use semaphore)
- Comprehensive logging (structlog), with correlation IDs per campaign
- Cost tracking: log token usage per Claude call, expose `/api/usage` endpoint

### Tests
- Unit tests for each service (mock external APIs)
- Integration test: full pipeline with all external calls mocked
- Aim for 70%+ coverage
- Include `pytest-asyncio`, `pytest-mock`

### Documentation
- `README.md`: 
  - Hero section with what it does + key metrics
  - Architecture diagram (use mermaid in markdown)
  - Quick start (env setup, db migration, run)
  - API examples with curl
  - Demo video placeholder
- `ARCHITECTURE.md`:
  - Problem statement (the case study narrative)
  - Solution overview
  - Why each tech choice
  - Trade-offs and what would change at scale
  - Cost analysis (per 1000 leads)
- Inline docstrings on all public functions

### Demo Mode
Critical: include a `--demo` mode that runs the full pipeline with **realistic synthetic data** (no API keys required). Use Faker + a JSON fixture of 50 fake leads. This way I can show the project working in a video without burning API credits.

Add a `make demo` command that:
1. Spins up Postgres in docker
2. Runs migrations
3. Seeds with fake leads
4. Runs pipeline with mocked AI responses (use a fixtures file with pre-generated qualification + emails)
5. Starts dashboard
6. Opens browser to localhost:3000

## Execution Plan

Work autonomously through this plan. After each phase, commit with a descriptive message. Don't ask me for clarification on minor decisions — make reasonable choices and document them in ARCHITECTURE.md.

**Phase 1 (foundation)**: Project scaffolding, env setup, DB schema + migrations, Pydantic models, .env.example
**Phase 2 (services)**: Implement scraper, enricher, qualifier, email_writer with full mocks first
**Phase 3 (orchestration)**: Pipeline worker, FastAPI endpoints, Slack notifier
**Phase 4 (dashboard)**: Next.js app with all views
**Phase 5 (tests)**: Unit + integration tests, ensure all pass
**Phase 6 (demo mode)**: Synthetic data, fixtures, make demo command
**Phase 7 (docs)**: README, ARCHITECTURE, mermaid diagrams, screenshot placeholders
**Phase 8 (deployment)**: Railway config, Dockerfile, verify it builds clean

## Constraints
- Do NOT call real external APIs during build — everything must work with mocks
- Do NOT assume any secrets exist — use `.env.example` with placeholders
- DO commit after each phase
- DO write code that someone reviewing your portfolio would think "this person is senior"
- If you hit ambiguity, choose the option that demos better in a video

## Success Criteria
When I wake up tomorrow, I should be able to:
1. `git clone` and `make demo` → see full pipeline working with fake data
2. Read README and understand the system in 5 minutes
3. Show a 3-minute Loom demo without any setup beyond `make demo`
4. Have a portfolio-ready GitHub repo I can link on Upwork

Begin now. Work through all 8 phases. Commit frequently.
