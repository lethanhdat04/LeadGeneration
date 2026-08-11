"use client";

import { ArrowUpRight, SearchX } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { Lead } from "@/lib/types";
import { scoreColor, statusColor } from "@/lib/utils";

interface Props {
  leads: Lead[];
  onSelect: (lead: Lead) => void;
}

export function LeadsTable({ leads, onSelect }: Props) {
  if (leads.length === 0) {
    return (
      <div className="flex flex-col items-center rounded-2xl border border-dashed bg-white/50 p-12 text-center">
        <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-2xl bg-stone-100">
          <SearchX className="h-5 w-5 text-stone-500" />
        </div>
        <div className="font-medium">No leads found</div>
        <div className="mt-1 text-sm text-muted-foreground">
          Launch a campaign or broaden the current filters.
        </div>
      </div>
    );
  }
  return (
    <div className="overflow-x-auto rounded-2xl border bg-card shadow-sm">
      <table className="w-full min-w-[780px] text-sm">
        <thead className="bg-muted/60 text-xs uppercase tracking-wide text-muted-foreground">
          <tr>
            <Th>Name</Th>
            <Th>Title</Th>
            <Th>Company</Th>
            <Th className="text-right">Score</Th>
            <Th>Status</Th>
            <Th>Drafts</Th>
            <Th className="w-10"></Th>
          </tr>
        </thead>
        <tbody>
          {leads.map((lead) => (
            <tr
              key={lead.id}
              onClick={() => onSelect(lead)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") onSelect(lead);
              }}
              tabIndex={0}
              className="cursor-pointer border-t transition-colors hover:bg-emerald-50/50 focus:bg-emerald-50/50 focus:outline-none"
            >
              <Td className="font-medium">{lead.full_name}</Td>
              <Td className="text-muted-foreground">{lead.title ?? "—"}</Td>
              <Td>{lead.company}</Td>
              <Td className="text-right">
                <Badge className={scoreColor(lead.score)}>
                  {lead.score ?? "—"}
                </Badge>
              </Td>
              <Td>
                <Badge className={statusColor(lead.status)}>
                  {lead.status.replace("_", " ")}
                </Badge>
              </Td>
              <Td>{lead.email_drafts.length}</Td>
              <Td>
                <ArrowUpRight className="h-4 w-4 text-muted-foreground" />
              </Td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Th({ children, className = "" }: React.PropsWithChildren<{ className?: string }>) {
  return <th className={`px-4 py-2 text-left font-medium ${className}`}>{children}</th>;
}

function Td({ children, className = "" }: React.PropsWithChildren<{ className?: string }>) {
  return <td className={`px-4 py-3 ${className}`}>{children}</td>;
}
