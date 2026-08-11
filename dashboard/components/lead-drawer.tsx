"use client";

import { useState } from "react";
import {
  Building2,
  Check,
  Copy,
  Download,
  Linkedin,
  Loader2,
  Mail,
  MapPin,
  Phone,
  Sparkles,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { EmailDraft, Lead } from "@/lib/types";
import { scoreColor, statusColor } from "@/lib/utils";

interface Props {
  lead: Lead | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onApprove: (lead: Lead) => Promise<void> | void;
  onMarkSent: (lead: Lead) => Promise<void> | void;
  exportUrl: string;
  busy?: boolean;
}

export function LeadDrawer({
  lead,
  open,
  onOpenChange,
  onApprove,
  onMarkSent,
  exportUrl,
  busy = false,
}: Props) {
  if (!lead) return null;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <div className="flex items-start justify-between pr-6">
            <div>
              <DialogTitle>{lead.full_name}</DialogTitle>
              <DialogDescription>
                {lead.title} · {lead.company}
              </DialogDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge className={scoreColor(lead.score)}>
                Score {lead.score ?? "—"}
              </Badge>
              <Badge className={statusColor(lead.status)}>{lead.status}</Badge>
              {lead.recommended_angle && (
                <Badge className="bg-zinc-100 text-zinc-700">
                  {lead.recommended_angle.replace("_", " ")}
                </Badge>
              )}
            </div>
          </div>
        </DialogHeader>

        <div className="grid gap-6 md:grid-cols-3">
          <div className="space-y-3 md:col-span-1">
            <SidebarSection title="Contact">
              {lead.email && <Row icon={<Mail className="h-4 w-4" />} value={lead.email} />}
              {lead.phone && <Row icon={<Phone className="h-4 w-4" />} value={lead.phone} />}
              {lead.location && (
                <Row icon={<MapPin className="h-4 w-4" />} value={lead.location} />
              )}
              {lead.linkedin_url && (
                <Row
                  icon={<Linkedin className="h-4 w-4" />}
                  value={
                    <a
                      href={lead.linkedin_url}
                      target="_blank"
                      rel="noreferrer"
                      className="underline"
                    >
                      View profile
                    </a>
                  }
                />
              )}
            </SidebarSection>

            <SidebarSection title="Company">
              <Row icon={<Building2 className="h-4 w-4" />} value={lead.company} />
              {lead.industry && <Row label="Industry" value={lead.industry} />}
              {lead.company_size && <Row label="Size" value={lead.company_size} />}
              {lead.funding_stage && <Row label="Funding" value={lead.funding_stage} />}
            </SidebarSection>

            <SidebarSection title="Hooks">
              <ul className="space-y-1.5 text-sm">
                {lead.hooks.map((hook, idx) => (
                  <li key={idx} className="flex gap-2">
                    <Sparkles className="h-4 w-4 shrink-0 text-amber-500" />
                    <span>{hook}</span>
                  </li>
                ))}
              </ul>
            </SidebarSection>
          </div>

          <div className="md:col-span-2 space-y-4">
            {lead.reasoning && (
              <div className="rounded-lg border bg-muted/40 p-4 text-sm">
                <div className="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">
                  Qualification reasoning
                </div>
                <div className="leading-relaxed">{lead.reasoning}</div>
              </div>
            )}

            {lead.email_drafts.length > 0 ? (
              <Tabs defaultValue="0" className="w-full">
                <TabsList className="w-full grid grid-cols-3">
                  {lead.email_drafts.map((d, idx) => (
                    <TabsTrigger key={idx} value={String(idx)}>
                      v{d.variant} · {d.angle.replace("_", " ")}
                    </TabsTrigger>
                  ))}
                </TabsList>
                {lead.email_drafts.map((draft, idx) => (
                  <TabsContent key={idx} value={String(idx)}>
                    <DraftCard draft={draft} />
                  </TabsContent>
                ))}
              </Tabs>
            ) : (
              <div className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">
                No email drafts yet — score below threshold or pipeline still running.
              </div>
            )}

            <div className="flex flex-wrap gap-2 border-t pt-4">
              <Button
                onClick={() => onApprove(lead)}
                disabled={busy || lead.status !== "ready_for_review"}
                className="bg-emerald-950"
              >
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Check className="h-4 w-4" />}
                {lead.status === "approved" || lead.status === "sent" ? "Approved" : "Approve lead"}
              </Button>
              <Button
                variant="outline"
                onClick={() => onMarkSent(lead)}
                disabled={busy || lead.status !== "approved"}
              >
                Mark as sent
              </Button>
              <Button variant="outline" asChild>
                <a href={exportUrl} target="_blank" rel="noreferrer">
                  <Download className="h-4 w-4" />
                  Export this lead
                </a>
              </Button>
            </div>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function SidebarSection({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="rounded-lg border p-3">
      <div className="mb-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">
        {title}
      </div>
      <div className="space-y-2 text-sm">{children}</div>
    </div>
  );
}

function Row({
  icon,
  label,
  value,
}: {
  icon?: React.ReactNode;
  label?: string;
  value: React.ReactNode;
}) {
  return (
    <div className="flex items-center gap-2">
      {icon}
      {label && <span className="text-muted-foreground">{label}:</span>}
      <span className="break-all">{value}</span>
    </div>
  );
}

function DraftCard({ draft }: { draft: EmailDraft }) {
  const [copied, setCopied] = useState(false);

  async function copyDraft() {
    await navigator.clipboard.writeText(`Subject: ${draft.subject}\n\n${draft.body}`);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1600);
  }

  return (
    <div className="space-y-3 rounded-xl border bg-card p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
        <div className="text-xs uppercase tracking-wide text-muted-foreground">
          Subject
        </div>
        <div className="font-medium">{draft.subject}</div>
        </div>
        <Button variant="ghost" size="sm" onClick={copyDraft}>
          {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
          {copied ? "Copied" : "Copy"}
        </Button>
      </div>
      <div>
        <div className="text-xs uppercase tracking-wide text-muted-foreground">
          Body ({draft.word_count ?? draft.body.split(" ").length} words)
        </div>
        <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed">
          {draft.body}
        </pre>
      </div>
    </div>
  );
}
