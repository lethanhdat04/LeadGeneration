"use client";

import { FormEvent, useState } from "react";
import { Loader2, Rocket } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import type { CampaignCreate } from "@/lib/types";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSubmit: (payload: CampaignCreate) => Promise<void>;
}

interface FormState {
  name: string;
  targetRoles: string;
  companySize: string;
  industries: string;
  geography: string;
  signals: string;
  leadCount: number;
}

const INITIAL_FORM: FormState = {
  name: "US SaaS engineering leaders",
  targetRoles: "CTO, VP Engineering, Head of Engineering",
  companySize: "10-200",
  industries: "SaaS, DevTools",
  geography: "United States",
  signals: "recently funded, hiring engineers, scaling infrastructure",
  leadCount: 25,
};

const splitValues = (value: string) =>
  value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);

export function CampaignDialog({ open, onOpenChange, onSubmit }: Props) {
  const [form, setForm] = useState<FormState>(INITIAL_FORM);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) =>
    setForm((current) => ({ ...current, [key]: value }));

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    const payload: CampaignCreate = {
      name: form.name,
      target_roles: splitValues(form.targetRoles),
      company_size: form.companySize,
      industries: splitValues(form.industries),
      geography: splitValues(form.geography),
      signals: splitValues(form.signals),
      lead_count: form.leadCount,
    };
    if (!payload.target_roles.length || !payload.industries.length) {
      setError("Add at least one target role and one industry.");
      return;
    }

    setSubmitting(true);
    try {
      await onSubmit(payload);
      onOpenChange(false);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not launch campaign.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl bg-[#fbfaf7]">
        <DialogHeader>
          <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-2xl bg-emerald-950 text-white">
            <Rocket className="h-5 w-5" />
          </div>
          <DialogTitle>Launch a lead campaign</DialogTitle>
          <DialogDescription>
            Define the ideal customer profile. The pipeline will find, enrich, score,
            and draft outreach for every qualified lead.
          </DialogDescription>
        </DialogHeader>

        <form className="space-y-5 pt-2" onSubmit={handleSubmit}>
          <Field label="Campaign name" htmlFor="campaign-name">
            <Input
              id="campaign-name"
              value={form.name}
              onChange={(event) => set("name", event.target.value)}
              required
            />
          </Field>

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Target roles" hint="Comma separated" htmlFor="target-roles">
              <Input
                id="target-roles"
                value={form.targetRoles}
                onChange={(event) => set("targetRoles", event.target.value)}
                required
              />
            </Field>
            <Field label="Company size" htmlFor="company-size">
              <Input
                id="company-size"
                value={form.companySize}
                onChange={(event) => set("companySize", event.target.value)}
                required
              />
            </Field>
            <Field label="Industries" hint="Comma separated" htmlFor="industries">
              <Input
                id="industries"
                value={form.industries}
                onChange={(event) => set("industries", event.target.value)}
                required
              />
            </Field>
            <Field label="Geography" hint="Comma separated" htmlFor="geography">
              <Input
                id="geography"
                value={form.geography}
                onChange={(event) => set("geography", event.target.value)}
                required
              />
            </Field>
          </div>

          <Field label="Buying signals" hint="Comma separated" htmlFor="signals">
            <Input
              id="signals"
              value={form.signals}
              onChange={(event) => set("signals", event.target.value)}
            />
          </Field>

          <Field label="Lead target" hint="1–500" htmlFor="lead-count">
            <Input
              id="lead-count"
              type="number"
              min={1}
              max={500}
              value={form.leadCount}
              onChange={(event) => set("leadCount", Number(event.target.value))}
              required
            />
          </Field>

          {error && (
            <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
              {error}
            </p>
          )}

          <div className="flex items-center justify-between border-t pt-5">
            <p className="max-w-xs text-xs leading-relaxed text-muted-foreground">
              Demo mode uses deterministic synthetic data and never calls paid APIs.
            </p>
            <Button type="submit" disabled={submitting} className="bg-emerald-950">
              {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Rocket className="h-4 w-4" />}
              {submitting ? "Launching…" : "Launch campaign"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function Field({
  label,
  hint,
  htmlFor,
  children,
}: {
  label: string;
  hint?: string;
  htmlFor: string;
  children: React.ReactNode;
}) {
  return (
    <div>
      <div className="mb-1.5 flex items-center justify-between gap-3">
        <label htmlFor={htmlFor} className="text-sm font-medium">
          {label}
        </label>
        {hint && <span className="text-xs text-muted-foreground">{hint}</span>}
      </div>
      {children}
    </div>
  );
}
