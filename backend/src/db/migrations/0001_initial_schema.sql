-- =============================================================================
-- Migration 0001: Initial schema for the lead generation pipeline.
--
-- The pipeline writes to four tables that mirror the stages:
--   campaigns      -> ICP definition + run metadata
--   raw_leads      -> output of Stage A (scrape)
--   enriched_leads -> output of Stage B (enrich)
--   leads          -> the canonical CRM-shaped record (Stages C+D land here)
--
-- We also keep a `usage_events` table that tracks Claude token consumption
-- per campaign so the /api/usage endpoint can return cost telemetry.
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ---------------------------------------------------------------------------
-- campaigns: one row per ICP run.
-- status transitions: pending -> scraping -> enriching -> qualifying ->
--                    drafting -> complete   (or 'failed' at any point)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS campaigns (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            TEXT NOT NULL,
    icp             JSONB NOT NULL,
    lead_count      INT  NOT NULL DEFAULT 50,
    status          TEXT NOT NULL DEFAULT 'pending',
    correlation_id  TEXT NOT NULL,
    error           TEXT,
    stats           JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_campaigns_status ON campaigns(status);
CREATE INDEX IF NOT EXISTS idx_campaigns_created ON campaigns(created_at DESC);

-- ---------------------------------------------------------------------------
-- raw_leads: rows as returned by the scraper. Intentionally loose schema —
-- we copy the raw JSON in `payload` so we never lose source data.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS raw_leads (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    campaign_id     UUID NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
    source          TEXT NOT NULL DEFAULT 'apify_linkedin',
    full_name       TEXT,
    title           TEXT,
    company         TEXT,
    linkedin_url    TEXT,
    location        TEXT,
    payload         JSONB NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_raw_leads_campaign ON raw_leads(campaign_id);

-- ---------------------------------------------------------------------------
-- enriched_leads: output of Apollo enrichment, linked back to raw_leads.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS enriched_leads (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    raw_lead_id     UUID NOT NULL REFERENCES raw_leads(id) ON DELETE CASCADE,
    campaign_id     UUID NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
    email           TEXT,
    phone           TEXT,
    company_size    TEXT,
    company_domain  TEXT,
    industry        TEXT,
    funding_stage   TEXT,
    funding_amount  TEXT,
    tech_stack      JSONB NOT NULL DEFAULT '[]'::jsonb,
    raw_apollo      JSONB,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_enriched_campaign ON enriched_leads(campaign_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_enriched_per_raw ON enriched_leads(raw_lead_id);

-- ---------------------------------------------------------------------------
-- leads: the canonical CRM record. One row per qualified-or-not lead.
-- Email drafts live in the `email_drafts` JSONB column as an array of
-- {variant, angle, subject, body} objects.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS leads (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    campaign_id        UUID NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
    raw_lead_id        UUID REFERENCES raw_leads(id) ON DELETE SET NULL,
    enriched_lead_id   UUID REFERENCES enriched_leads(id) ON DELETE SET NULL,
    full_name          TEXT NOT NULL,
    title              TEXT,
    company            TEXT NOT NULL,
    email              TEXT,
    phone              TEXT,
    linkedin_url       TEXT,
    location           TEXT,
    industry           TEXT,
    company_size       TEXT,
    funding_stage      TEXT,
    score              INT,
    reasoning          TEXT,
    hooks              JSONB NOT NULL DEFAULT '[]'::jsonb,
    recommended_angle  TEXT,
    email_drafts       JSONB NOT NULL DEFAULT '[]'::jsonb,
    status             TEXT NOT NULL DEFAULT 'new',
    -- statuses: new | qualified | rejected | ready_for_review | approved | sent
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_leads_campaign  ON leads(campaign_id);
CREATE INDEX IF NOT EXISTS idx_leads_status    ON leads(status);
CREATE INDEX IF NOT EXISTS idx_leads_score     ON leads(score DESC);
CREATE INDEX IF NOT EXISTS idx_leads_company   ON leads(company);

-- ---------------------------------------------------------------------------
-- usage_events: per-call telemetry. Powers /api/usage and cost dashboards.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS usage_events (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    campaign_id     UUID REFERENCES campaigns(id) ON DELETE CASCADE,
    stage           TEXT NOT NULL,    -- qualify | email_draft
    model           TEXT NOT NULL,
    input_tokens    INT  NOT NULL DEFAULT 0,
    output_tokens   INT  NOT NULL DEFAULT 0,
    cost_usd        NUMERIC(10, 6) NOT NULL DEFAULT 0,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_usage_campaign ON usage_events(campaign_id);
CREATE INDEX IF NOT EXISTS idx_usage_stage    ON usage_events(stage);
