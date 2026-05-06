import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function scoreColor(score: number | null | undefined): string {
  if (score == null) return "bg-zinc-100 text-zinc-700";
  if (score >= 9) return "bg-emerald-100 text-emerald-700";
  if (score >= 7) return "bg-green-100 text-green-700";
  if (score >= 5) return "bg-amber-100 text-amber-700";
  return "bg-red-100 text-red-700";
}

export function statusColor(status: string): string {
  switch (status) {
    case "ready_for_review":
      return "bg-blue-100 text-blue-700";
    case "approved":
      return "bg-purple-100 text-purple-700";
    case "sent":
      return "bg-emerald-100 text-emerald-700";
    case "qualified":
      return "bg-green-100 text-green-700";
    case "rejected":
      return "bg-red-50 text-red-600";
    default:
      return "bg-zinc-100 text-zinc-600";
  }
}
