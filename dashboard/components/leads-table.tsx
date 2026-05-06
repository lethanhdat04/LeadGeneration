"use client";

import { ArrowUpRight } from "lucide-react";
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
      <div className="rounded-lg border border-dashed p-12 text-center text-sm text-muted-foreground">
        No leads match these filters.
      </div>
    );
  }
  return (
    <div className="overflow-hidden rounded-lg border bg-card">
      <table className="w-full text-sm">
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
              className="cursor-pointer border-t transition-colors hover:bg-accent/40"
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
