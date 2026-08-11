import type {
  ApiInfo,
  Campaign,
  CampaignCreate,
  Lead,
  LeadStatus,
  UsageSummary,
} from "./types";

const BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ??
  "http://localhost:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    ...init,
    headers: { "content-type": "application/json", ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    let detail = body || res.statusText;
    try {
      const parsed = JSON.parse(body) as { detail?: string };
      detail = parsed.detail ?? detail;
    } catch {
      // The response is plain text; use it as-is.
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export const api = {
  info: () => request<ApiInfo>("/"),
  createCampaign: (payload: CampaignCreate) =>
    request<Campaign>("/api/campaigns", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listCampaigns: () => request<Campaign[]>("/api/campaigns"),
  listLeads: (params: {
    campaignId?: string;
    minScore?: number;
    maxScore?: number;
    status?: LeadStatus;
    limit?: number;
  } = {}) => {
    const qs = new URLSearchParams();
    if (params.campaignId) qs.set("campaign_id", params.campaignId);
    if (params.minScore != null) qs.set("min_score", String(params.minScore));
    if (params.maxScore != null) qs.set("max_score", String(params.maxScore));
    if (params.status) qs.set("status", params.status);
    if (params.limit) qs.set("limit", String(params.limit));
    const q = qs.toString();
    return request<Lead[]>(`/api/leads${q ? "?" + q : ""}`);
  },
  getLead: (id: string) => request<Lead>(`/api/leads/${id}`),
  approveLead: (id: string) =>
    request<Lead>(`/api/leads/${id}/approve`, { method: "POST" }),
  markSent: (id: string) =>
    request<Lead>(`/api/leads/${id}/sent`, { method: "POST" }),
  usage: (campaignId?: string) =>
    request<UsageSummary>(
      `/api/usage${campaignId ? `?campaign_id=${encodeURIComponent(campaignId)}` : ""}`,
    ),
  csvExportUrl: (params: {
    leadId?: string;
    campaignId?: string;
    minScore?: number;
    maxScore?: number;
    status?: LeadStatus;
  } = {}) => {
    const qs = new URLSearchParams();
    if (params.leadId) qs.set("lead_id", params.leadId);
    if (params.campaignId) qs.set("campaign_id", params.campaignId);
    if (params.minScore != null) qs.set("min_score", String(params.minScore));
    if (params.maxScore != null) qs.set("max_score", String(params.maxScore));
    if (params.status) qs.set("status", params.status);
    const q = qs.toString();
    return `${BASE_URL}/api/leads.csv${q ? "?" + q : ""}`;
  },
};
