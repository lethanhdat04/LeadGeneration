import { AlertTriangle, Check, Loader2 } from "lucide-react";
import type { Campaign, CampaignStatus } from "@/lib/types";

const STAGES: Array<{ status: CampaignStatus; label: string }> = [
  { status: "pending", label: "Queued" },
  { status: "scraping", label: "Find" },
  { status: "enriching", label: "Enrich" },
  { status: "qualifying", label: "Score" },
  { status: "drafting", label: "Draft" },
  { status: "complete", label: "Ready" },
];

export const RUNNING_STATUSES: CampaignStatus[] = [
  "pending",
  "scraping",
  "enriching",
  "qualifying",
  "drafting",
];

export function CampaignProgress({ campaign }: { campaign: Campaign }) {
  const failed = campaign.status === "failed";
  const currentIndex = failed
    ? -1
    : Math.max(0, STAGES.findIndex((stage) => stage.status === campaign.status));
  const progress = failed ? 100 : (currentIndex / (STAGES.length - 1)) * 100;
  const isRunning = RUNNING_STATUSES.includes(campaign.status);

  return (
    <section className="overflow-hidden rounded-3xl border border-white/10 bg-emerald-950 px-5 py-5 text-white shadow-[0_18px_60px_-32px_rgba(2,44,34,0.8)] md:px-7">
      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div>
          <div className="mb-1 flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.18em] text-emerald-300">
            {failed ? (
              <AlertTriangle className="h-3.5 w-3.5" />
            ) : isRunning ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Check className="h-3.5 w-3.5" />
            )}
            {failed ? "Needs attention" : isRunning ? "Pipeline running" : "Campaign complete"}
          </div>
          <h2 className="text-lg font-semibold tracking-tight">{campaign.name}</h2>
          <p className="mt-1 max-w-2xl text-sm text-emerald-100/70">
            {failed
              ? campaign.error ?? "The campaign stopped before completion."
              : `${campaign.icp.target_roles.join(", ")} · ${campaign.icp.industries.join(", ")} · ${campaign.lead_count} leads`}
          </p>
        </div>
        <div className="grid grid-cols-3 gap-5 text-sm sm:grid-cols-3">
          <Metric label="Qualified" value={campaign.stats.qualified_leads} />
          <Metric label="Drafts" value={campaign.stats.email_drafts} />
          <Metric label="Cost" value={`$${campaign.stats.total_cost_usd.toFixed(2)}`} />
        </div>
      </div>

      <div className="relative mt-6">
        <div className="absolute left-0 right-0 top-3 h-px bg-white/15" />
        <div
          className={`absolute left-0 top-3 h-px transition-all duration-700 ${failed ? "bg-red-400" : "bg-emerald-300"}`}
          style={{ width: `${progress}%` }}
        />
        <div className="relative grid grid-cols-6">
          {STAGES.map((stage, index) => {
            const reached = !failed && index <= currentIndex;
            const active = stage.status === campaign.status;
            return (
              <div key={stage.status} className="flex flex-col items-center gap-2">
                <span
                  className={`z-10 flex h-6 w-6 items-center justify-center rounded-full border text-[10px] transition-colors ${
                    reached
                      ? "border-emerald-300 bg-emerald-300 text-emerald-950"
                      : "border-white/20 bg-emerald-950 text-white/45"
                  } ${active ? "ring-4 ring-emerald-300/15" : ""}`}
                >
                  {reached && !active ? <Check className="h-3 w-3" /> : index + 1}
                </span>
                <span className={`text-[11px] ${reached ? "text-white" : "text-white/40"}`}>
                  {stage.label}
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}

function Metric({ label, value }: { label: string; value: string | number }) {
  return (
    <div>
      <div className="text-lg font-semibold tabular-nums">{value}</div>
      <div className="text-xs text-emerald-100/55">{label}</div>
    </div>
  );
}
