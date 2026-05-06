"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  Cell,
} from "recharts";
import type { Lead } from "@/lib/types";

const BUCKET_COLORS: Record<string, string> = {
  "1-2": "#fca5a5",
  "3-4": "#fdba74",
  "5-6": "#fcd34d",
  "7-8": "#86efac",
  "9-10": "#34d399",
};

export function ScoreDistribution({ leads }: { leads: Lead[] }) {
  const buckets: Record<string, number> = {
    "1-2": 0,
    "3-4": 0,
    "5-6": 0,
    "7-8": 0,
    "9-10": 0,
  };
  for (const lead of leads) {
    if (lead.score == null) continue;
    if (lead.score <= 2) buckets["1-2"]++;
    else if (lead.score <= 4) buckets["3-4"]++;
    else if (lead.score <= 6) buckets["5-6"]++;
    else if (lead.score <= 8) buckets["7-8"]++;
    else buckets["9-10"]++;
  }
  const data = Object.entries(buckets).map(([range, count]) => ({ range, count }));

  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={data} margin={{ top: 10, right: 10, bottom: 10, left: -10 }}>
        <CartesianGrid strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="range" tickLine={false} axisLine={false} />
        <YAxis tickLine={false} axisLine={false} allowDecimals={false} />
        <Tooltip cursor={{ fill: "rgba(0,0,0,0.04)" }} />
        <Bar dataKey="count" radius={[6, 6, 0, 0]}>
          {data.map((entry) => (
            <Cell key={entry.range} fill={BUCKET_COLORS[entry.range]} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
