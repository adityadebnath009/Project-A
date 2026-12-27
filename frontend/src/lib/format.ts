import type { AgentStatus, Severity } from "../types/report";

export const SEVERITY_ORDER: Severity[] = [
  "critical",
  "high",
  "medium",
  "low",
  "informational",
];

export interface SeverityMeta {
  key: Severity;
  shortLabel: string;
  bracketLabel: string;
  textClass: string;
  borderClass: string;
}

export const SEVERITY_META: Record<Severity, SeverityMeta> = {
  critical: {
    key: "critical",
    shortLabel: "crit",
    bracketLabel: "[crit]",
    textClass: "text-[#f87171]",
    borderClass: "border-[#f87171]/60",
  },
  high: {
    key: "high",
    shortLabel: "high",
    bracketLabel: "[high]",
    textClass: "text-[#fb923c]",
    borderClass: "border-[#fb923c]/60",
  },
  medium: {
    key: "medium",
    shortLabel: "med",
    bracketLabel: "[med]",
    textClass: "text-[#fbbf24]",
    borderClass: "border-[#fbbf24]/60",
  },
  low: {
    key: "low",
    shortLabel: "low",
    bracketLabel: "[low]",
    textClass: "text-[#60a5fa]",
    borderClass: "border-[#60a5fa]/60",
  },
  informational: {
    key: "informational",
    shortLabel: "info",
    bracketLabel: "[info]",
    textClass: "text-[#90949c]",
    borderClass: "border-[rgba(242,243,245,0.22)]",
  },
};

export const AGENT_STATUS_META: Record<
  AgentStatus,
  { symbol: string; label: string; textClass: string }
> = {
  completed: { symbol: "✓", label: "completed", textClass: "text-[#4ade80]" },
  failed: { symbol: "✗", label: "failed", textClass: "text-[#f87171]" },
  timed_out: { symbol: "!", label: "timed_out", textClass: "text-[#fbbf24]" },
  unavailable: {
    symbol: "○",
    label: "unavailable",
    textClass: "text-[#90949c]",
  },
};

export function overallStatusClass(status: string): string {
  if (status === "complete") return "text-[#4ade80]";
  if (status === "partial") return "text-[#fbbf24]";
  return "text-[#f87171]";
}

export function formatLatencyMs(ms: number): string {
  const rounded = Math.round(ms);
  return `${rounded.toLocaleString("en-US")} ms`;
}

export function formatDurationSeconds(ms: number): string {
  return `${(ms / 1000).toFixed(1)}s`;
}

export function shortId(value: string, length = 8): string {
  return value.slice(0, length);
}

export function formatPortPath(baseUrl: string): string {
  try {
    const parsed = new URL(baseUrl);
    return parsed.port ? `:${parsed.port}/a2a` : `${parsed.host}/a2a`;
  } catch {
    return `${baseUrl.replace(/\/$/, "")}/a2a`;
  }
}

export function downloadTextFile(
  filename: string,
  content: string,
  mimeType: string
): void {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}
