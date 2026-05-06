"use client";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import type { Campaign, LeadStatus } from "@/lib/types";

export interface FilterState {
  campaignId?: string;
  minScore?: number;
  maxScore?: number;
  status?: LeadStatus;
}

interface Props {
  campaigns: Campaign[];
  value: FilterState;
  onChange: (next: FilterState) => void;
}

const STATUS_OPTIONS: LeadStatus[] = [
  "qualified",
  "rejected",
  "ready_for_review",
  "approved",
  "sent",
];

export function Filters({ campaigns, value, onChange }: Props) {
  const set = (key: keyof FilterState, raw: string | number | undefined) => {
    const next: FilterState = { ...value };
    if (raw === undefined || raw === "" || raw === "all") {
      delete next[key];
    } else {
      // @ts-expect-error narrow at runtime
      next[key] = raw;
    }
    onChange(next);
  };

  return (
    <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
      <div>
        <label className="mb-1 block text-xs font-medium text-muted-foreground">
          Campaign
        </label>
        <Select
          value={value.campaignId ?? "all"}
          onValueChange={(v) => set("campaignId", v === "all" ? undefined : v)}
        >
          <SelectTrigger>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All campaigns</SelectItem>
            {campaigns.map((c) => (
              <SelectItem key={c.id} value={c.id}>
                {c.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <div>
        <label className="mb-1 block text-xs font-medium text-muted-foreground">
          Min score
        </label>
        <Input
          type="number"
          min={1}
          max={10}
          value={value.minScore ?? ""}
          onChange={(e) =>
            set("minScore", e.target.value ? Number(e.target.value) : undefined)
          }
        />
      </div>

      <div>
        <label className="mb-1 block text-xs font-medium text-muted-foreground">
          Max score
        </label>
        <Input
          type="number"
          min={1}
          max={10}
          value={value.maxScore ?? ""}
          onChange={(e) =>
            set("maxScore", e.target.value ? Number(e.target.value) : undefined)
          }
        />
      </div>

      <div>
        <label className="mb-1 block text-xs font-medium text-muted-foreground">
          Status
        </label>
        <Select
          value={value.status ?? "all"}
          onValueChange={(v) => set("status", v === "all" ? undefined : (v as LeadStatus))}
        >
          <SelectTrigger>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All</SelectItem>
            {STATUS_OPTIONS.map((s) => (
              <SelectItem key={s} value={s}>
                {s.replace("_", " ")}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
    </div>
  );
}
