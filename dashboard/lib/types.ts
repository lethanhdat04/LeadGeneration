// Mirrors the Pydantic models in backend/src/models. Kept thin — the
// dashboard only needs the fields it renders.

export type LeadStatus =
  | "new"
  | "qualified"
  | "rejected"
  | "ready_for_review"
  | "approved"
  | "sent";

export type CampaignStatus =
  | "pending"
  | "scraping"
  | "enriching"
  | "qualifying"
  | "drafting"
  | "complete"
  | "failed";

export type RecommendedAngle =
  | "pain_point"
  | "social_proof"
  | "curiosity"
  | "value_prop";

export interface EmailDraft {
  variant: number;
  angle: RecommendedAngle;
  subject: string;
  body: string;
  word_count?: number;
}

export interface Lead {
  id: string;
  campaign_id: string;
  full_name: string;
  title: string | null;
  company: string;
  email: string | null;
  phone: string | null;
  linkedin_url: string | null;
  location: string | null;
  industry: string | null;
  company_size: string | null;
  funding_stage: string | null;
  score: number | null;
  reasoning: string | null;
  hooks: string[];
  recommended_angle: RecommendedAngle | null;
  email_drafts: EmailDraft[];
  status: LeadStatus;
  created_at: string | null;
  updated_at: string | null;
}

export interface CampaignStats {
  raw_leads: number;
  enriched_leads: number;
  qualified_leads: number;
  email_drafts: number;
  avg_score: number | null;
  total_tokens: number;
  total_cost_usd: number;
}

export interface Campaign {
  id: string;
  name: string;
  icp: {
    target_roles: string[];
    company_size: string;
    industries: string[];
    geography: string[];
    signals: string[];
  };
  lead_count: number;
  status: CampaignStatus;
  correlation_id: string;
  error: string | null;
  stats: CampaignStats;
  created_at: string;
  updated_at: string;
}

export interface CampaignCreate {
  name: string;
  target_roles: string[];
  company_size: string;
  industries: string[];
  geography: string[];
  signals: string[];
  lead_count: number;
}

export interface ApiInfo {
  name: string;
  version: string;
  demo_mode: boolean;
}

export interface UsageSummary {
  total_events: number;
  total_input_tokens: number;
  total_output_tokens: number;
  total_cost_usd: number;
  by_stage: Record<
    string,
    { events: number; input_tokens: number; output_tokens: number; cost_usd: number }
  >;
}
