import type { Campaign, Lead, LeadStatus, UsageSummary } from "./types";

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
    const detail = await res.text().catch(() => res.statusText);
    throw new Error(`api ${res.status}: ${detail}`);
  }
  return (await res.json()) as T;
}

export const api = {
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
  usage: () => request<UsageSummary>("/api/usage"),
  csvExportUrl: (params: { campaignId?: string; minScore?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.campaignId) qs.set("campaign_id", params.campaignId);
    if (params.minScore != null) qs.set("min_score", String(params.minScore));
    const q = qs.toString();
    return `${BASE_URL}/api/leads.csv${q ? "?" + q : ""}`;
  },
};
