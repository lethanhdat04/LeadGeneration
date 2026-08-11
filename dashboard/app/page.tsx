"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  BarChart3,
  CheckCircle2,
  Coins,
  Download,
  ListChecks,
  RefreshCw,
  Rocket,
  Sparkles,
} from "lucide-react";
import { CampaignDialog } from "@/components/campaign-dialog";
import { CampaignProgress, RUNNING_STATUSES } from "@/components/campaign-progress";
import { Filters, type FilterState } from "@/components/filters";
import { LeadDrawer } from "@/components/lead-drawer";
import { LeadsTable } from "@/components/leads-table";
import { ScoreDistribution } from "@/components/score-distribution";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import type { ApiInfo, Campaign, CampaignCreate, Lead, UsageSummary } from "@/lib/types";

export default function DashboardPage() {
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [info, setInfo] = useState<ApiInfo | null>(null);
  const [filters, setFilters] = useState<FilterState>({});
  const [selected, setSelected] = useState<Lead | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);
  const [campaignDialogOpen, setCampaignDialogOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(
    async (background = false) => {
      background ? setRefreshing(true) : setLoading(true);
      setError(null);
      try {
        const [campaignData, leadData, usageData, apiInfo] = await Promise.all([
          api.listCampaigns(),
          api.listLeads(filters),
          api.usage(filters.campaignId),
          api.info(),
        ]);
        setCampaigns(campaignData);
        setLeads(leadData);
        setUsage(usageData);
        setInfo(apiInfo);
        setSelected((current) =>
          current ? leadData.find((lead) => lead.id === current.id) ?? current : null,
        );
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Could not reach the pipeline API.");
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [filters],
  );

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const hasRunningCampaign = campaigns.some((campaign) =>
    RUNNING_STATUSES.includes(campaign.status),
  );

  useEffect(() => {
    if (!hasRunningCampaign) return;
    const timer = window.setInterval(() => void loadData(true), 2500);
    return () => window.clearInterval(timer);
  }, [hasRunningCampaign, loadData]);

  const stats = useMemo(() => {
    const scored = leads.filter((lead) => lead.score != null);
    const qualified = scored.filter((lead) => (lead.score ?? 0) >= 7);
    const drafts = leads.reduce((total, lead) => total + lead.email_drafts.length, 0);
    const average = scored.length
      ? scored.reduce((total, lead) => total + (lead.score ?? 0), 0) / scored.length
      : 0;
    return {
      total: leads.length,
      qualified: qualified.length,
      drafts,
      average: average.toFixed(1),
    };
  }, [leads]);

  const focusCampaign = useMemo(() => {
    if (filters.campaignId) {
      return campaigns.find((campaign) => campaign.id === filters.campaignId) ?? null;
    }
    return (
      campaigns.find((campaign) => RUNNING_STATUSES.includes(campaign.status)) ??
      campaigns[0] ??
      null
    );
  }, [campaigns, filters.campaignId]);

  function showNotice(message: string) {
    setNotice(message);
    window.setTimeout(() => setNotice(null), 3200);
  }

  async function handleCreateCampaign(payload: CampaignCreate) {
    const campaign = await api.createCampaign(payload);
    setCampaigns((current) => [campaign, ...current]);
    setFilters({ campaignId: campaign.id });
    showNotice(`Campaign “${campaign.name}” is now running.`);
  }

  async function handleApprove(lead: Lead) {
    setActionBusy(true);
    try {
      const fresh = await api.approveLead(lead.id);
      setSelected(fresh);
      setLeads((current) => current.map((item) => (item.id === fresh.id ? fresh : item)));
      showNotice(`${fresh.full_name} is approved and ready for outreach.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not approve this lead.");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleMarkSent(lead: Lead) {
    setActionBusy(true);
    try {
      const fresh = await api.markSent(lead.id);
      setSelected(fresh);
      setLeads((current) => current.map((item) => (item.id === fresh.id ? fresh : item)));
      showNotice(`${fresh.full_name} was marked as sent.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not update this lead.");
    } finally {
      setActionBusy(false);
    }
  }

  const exportUrl = api.csvExportUrl({
    campaignId: filters.campaignId,
    minScore: filters.minScore,
    maxScore: filters.maxScore,
    status: filters.status,
  });

  return (
    <main className="min-h-screen bg-[#f5f3ed] pb-16">
      <div className="border-b border-stone-200/80 bg-[#fbfaf7]">
        <div className="mx-auto flex max-w-[1500px] items-center justify-between px-5 py-4 md:px-8">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-emerald-950 text-white shadow-sm">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <div className="font-semibold tracking-tight">SignalForge</div>
              <div className="text-xs text-muted-foreground">AI outbound workspace</div>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {info && (
              <span className="hidden items-center gap-2 rounded-full border bg-white px-3 py-1.5 text-xs text-muted-foreground sm:flex">
                <span className={`h-2 w-2 rounded-full ${info.demo_mode ? "bg-amber-400" : "bg-emerald-500"}`} />
                {info.demo_mode ? "Safe demo mode" : "Production mode"}
              </span>
            )}
            <Button
              variant="ghost"
              size="icon"
              onClick={() => void loadData(true)}
              aria-label="Refresh dashboard"
              title="Refresh dashboard"
            >
              <RefreshCw className={`h-4 w-4 ${refreshing ? "animate-spin" : ""}`} />
            </Button>
          </div>
        </div>
      </div>

      <div className="mx-auto max-w-[1500px] space-y-6 px-5 py-8 md:px-8 md:py-10">
        <header className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <p className="mb-3 text-xs font-semibold uppercase tracking-[0.22em] text-emerald-800">
              Lead intelligence, end to end
            </p>
            <h1 className="max-w-3xl text-4xl font-semibold tracking-[-0.04em] text-stone-950 md:text-5xl">
              From an ICP to outreach that feels researched.
            </h1>
            <p className="mt-4 max-w-2xl text-base leading-relaxed text-stone-600">
              Find the right people, enrich the signal, qualify the fit, and review
              three personalized email angles—all in one auditable pipeline.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" asChild className="bg-white">
              <a href={exportUrl} target="_blank" rel="noreferrer">
                <Download className="h-4 w-4" />
                Export current view
              </a>
            </Button>
            <Button className="bg-emerald-950" onClick={() => setCampaignDialogOpen(true)}>
              <Rocket className="h-4 w-4" />
              New campaign
            </Button>
          </div>
        </header>

        {focusCampaign && <CampaignProgress campaign={focusCampaign} />}

        {notice && (
          <div className="flex items-center gap-2 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
            <CheckCircle2 className="h-4 w-4" />
            {notice}
          </div>
        )}

        {error && (
          <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}. Verify that the API is available at{" "}
            <code>{process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000"}</code>.
          </div>
        )}

        <section className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
          <StatCard icon={<ListChecks className="h-5 w-5" />} label="Visible leads" value={stats.total} />
          <StatCard icon={<Sparkles className="h-5 w-5" />} label="Qualified ≥7" value={stats.qualified} tone="emerald" />
          <StatCard icon={<BarChart3 className="h-5 w-5" />} label="Email drafts" value={stats.drafts} tone="blue" />
          <StatCard icon={<CheckCircle2 className="h-5 w-5" />} label="Average score" value={stats.average} tone="violet" />
          <StatCard icon={<Coins className="h-5 w-5" />} label="AI cost" value={`$${(usage?.total_cost_usd ?? 0).toFixed(2)}`} tone="amber" className="col-span-2 md:col-span-1" />
        </section>

        <section className="grid gap-4 xl:grid-cols-[0.75fr_1.25fr]">
          <Card className="border-stone-200/80 bg-[#fbfaf7]">
            <CardHeader className="pb-3">
              <CardTitle>Fit score distribution</CardTitle>
              <p className="text-sm text-muted-foreground">Lead quality across the current view.</p>
            </CardHeader>
            <CardContent>
              <ScoreDistribution leads={leads} />
            </CardContent>
          </Card>

          <Card className="border-stone-200/80 bg-[#fbfaf7]">
            <CardHeader className="pb-3">
              <CardTitle>Review queue</CardTitle>
              <p className="text-sm text-muted-foreground">
                Narrow the workspace by campaign, score, or sales status.
              </p>
            </CardHeader>
            <CardContent>
              <Filters campaigns={campaigns} value={filters} onChange={setFilters} />
            </CardContent>
          </Card>
        </section>

        <section>
          <div className="mb-3 flex items-end justify-between">
            <div>
              <h2 className="text-xl font-semibold tracking-tight">Lead review</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Open a lead to inspect evidence, compare drafts, and approve outreach.
              </p>
            </div>
            <span className="text-sm tabular-nums text-muted-foreground">{leads.length} results</span>
          </div>
          {loading ? <LeadTableSkeleton /> : <LeadsTable leads={leads} onSelect={setSelected} />}
        </section>
      </div>

      <CampaignDialog
        open={campaignDialogOpen}
        onOpenChange={setCampaignDialogOpen}
        onSubmit={handleCreateCampaign}
      />
      <LeadDrawer
        lead={selected}
        open={!!selected}
        onOpenChange={(open) => !open && setSelected(null)}
        onApprove={handleApprove}
        onMarkSent={handleMarkSent}
        exportUrl={api.csvExportUrl({ leadId: selected?.id })}
        busy={actionBusy}
      />
    </main>
  );
}

function StatCard({
  icon,
  label,
  value,
  tone = "stone",
  className = "",
}: {
  icon: React.ReactNode;
  label: string;
  value: number | string;
  tone?: "stone" | "emerald" | "blue" | "violet" | "amber";
  className?: string;
}) {
  const tones = {
    stone: "bg-stone-100 text-stone-700",
    emerald: "bg-emerald-100 text-emerald-800",
    blue: "bg-sky-100 text-sky-800",
    violet: "bg-violet-100 text-violet-800",
    amber: "bg-amber-100 text-amber-800",
  };
  return (
    <Card className={`border-stone-200/80 bg-[#fbfaf7] ${className}`}>
      <CardContent className="flex items-center gap-3 p-4 md:p-5">
        <div className={`rounded-xl p-2.5 ${tones[tone]}`}>{icon}</div>
        <div>
          <div className="text-xs text-muted-foreground">{label}</div>
          <div className="mt-0.5 text-2xl font-semibold tracking-tight tabular-nums">{value}</div>
        </div>
      </CardContent>
    </Card>
  );
}

function LeadTableSkeleton() {
  return (
    <div className="overflow-hidden rounded-2xl border bg-[#fbfaf7] p-5">
      <div className="space-y-4 animate-pulse">
        {[0, 1, 2, 3].map((item) => (
          <div key={item} className="grid grid-cols-4 gap-4">
            <div className="h-4 rounded bg-stone-200" />
            <div className="h-4 rounded bg-stone-100" />
            <div className="h-4 rounded bg-stone-100" />
            <div className="h-4 rounded bg-stone-100" />
          </div>
        ))}
      </div>
    </div>
  );
}
