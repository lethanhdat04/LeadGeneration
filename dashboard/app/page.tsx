"use client";

import { useEffect, useMemo, useState } from "react";
import { Sparkles, Download, BarChart3, ListChecks } from "lucide-react";
import { Filters, type FilterState } from "@/components/filters";
import { LeadDrawer } from "@/components/lead-drawer";
import { LeadsTable } from "@/components/leads-table";
import { ScoreDistribution } from "@/components/score-distribution";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { api } from "@/lib/api";
import type { Campaign, Lead } from "@/lib/types";

export default function DashboardPage() {
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [filters, setFilters] = useState<FilterState>({});
  const [selected, setSelected] = useState<Lead | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Initial + filter-driven fetch
  useEffect(() => {
    let cancelled = false;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const [c, l] = await Promise.all([
          api.listCampaigns(),
          api.listLeads(filters),
        ]);
        if (cancelled) return;
        setCampaigns(c);
        setLeads(l);
      } catch (err) {
        if (cancelled) return;
        setError(String(err));
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [filters]);

  const stats = useMemo(() => {
    const scored = leads.filter((l) => l.score != null);
    const qualified = scored.filter((l) => (l.score ?? 0) >= 7);
    const drafts = leads.reduce((acc, l) => acc + l.email_drafts.length, 0);
    const avg =
      scored.length === 0
        ? 0
        : scored.reduce((acc, l) => acc + (l.score ?? 0), 0) / scored.length;
    return {
      total: leads.length,
      qualified: qualified.length,
      drafts,
      avg: avg.toFixed(1),
    };
  }, [leads]);

  async function handleApprove(lead: Lead) {
    await api.approveLead(lead.id);
    const fresh = await api.getLead(lead.id);
    setSelected(fresh);
    setLeads((prev) => prev.map((l) => (l.id === fresh.id ? fresh : l)));
    window.open(api.csvExportUrl({ campaignId: lead.campaign_id }), "_blank");
  }

  async function handleMarkSent(lead: Lead) {
    await api.markSent(lead.id);
    const fresh = await api.getLead(lead.id);
    setSelected(fresh);
    setLeads((prev) => prev.map((l) => (l.id === fresh.id ? fresh : l)));
  }

  return (
    <main className="container mx-auto px-6 py-8">
      <header className="mb-8 flex flex-col gap-2 md:flex-row md:items-end md:justify-between">
        <div>
          <h1 className="flex items-center gap-2 text-3xl font-bold tracking-tight">
            <Sparkles className="h-7 w-7 text-amber-500" />
            Lead Pipeline
          </h1>
          <p className="text-muted-foreground">
            AI-driven scraping, enrichment, qualification, and outreach.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" asChild>
            <a
              href={api.csvExportUrl({ campaignId: filters.campaignId })}
              target="_blank"
              rel="noreferrer"
            >
              <Download className="mr-2 h-4 w-4" />
              Export CSV
            </a>
          </Button>
        </div>
      </header>

      <section className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-4">
        <StatCard
          icon={<ListChecks className="h-5 w-5" />}
          label="Leads"
          value={stats.total}
        />
        <StatCard
          icon={<Sparkles className="h-5 w-5 text-emerald-500" />}
          label="Qualified (≥7)"
          value={stats.qualified}
        />
        <StatCard
          icon={<BarChart3 className="h-5 w-5 text-blue-500" />}
          label="Email drafts"
          value={stats.drafts}
        />
        <StatCard
          icon={<BarChart3 className="h-5 w-5 text-purple-500" />}
          label="Avg score"
          value={stats.avg}
        />
      </section>

      <section className="mb-6 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Score distribution</CardTitle>
            <CardDescription>How leads scored against the ICP.</CardDescription>
          </CardHeader>
          <CardContent>
            <ScoreDistribution leads={leads} />
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Filters</CardTitle>
            <CardDescription>Narrow leads by campaign, score, or status.</CardDescription>
          </CardHeader>
          <CardContent>
            <Filters
              campaigns={campaigns}
              value={filters}
              onChange={setFilters}
            />
          </CardContent>
        </Card>
      </section>

      {error && (
        <div className="mb-4 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive">
          {error}. Make sure the backend is running at{" "}
          <code>{process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000"}</code>.
        </div>
      )}

      {loading ? (
        <div className="rounded-lg border p-8 text-center text-sm text-muted-foreground">
          Loading…
        </div>
      ) : (
        <LeadsTable leads={leads} onSelect={setSelected} />
      )}

      <LeadDrawer
        lead={selected}
        open={!!selected}
        onOpenChange={(o) => !o && setSelected(null)}
        onApprove={handleApprove}
        onMarkSent={handleMarkSent}
      />
    </main>
  );
}

function StatCard({
  icon,
  label,
  value,
}: {
  icon: React.ReactNode;
  label: string;
  value: number | string;
}) {
  return (
    <Card>
      <CardContent className="flex items-center gap-3 py-5">
        <div className="rounded-md bg-muted p-2">{icon}</div>
        <div>
          <div className="text-xs uppercase tracking-wide text-muted-foreground">
            {label}
          </div>
          <div className="text-2xl font-semibold">{value}</div>
        </div>
      </CardContent>
    </Card>
  );
}
