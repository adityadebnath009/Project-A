export type Severity = "critical" | "high" | "medium" | "low" | "informational";

export type AgentStatus = "completed" | "failed" | "timed_out" | "unavailable";

export type OverallStatus = "complete" | "partial" | "failed";

export interface PRMetadata {
  owner: string;
  repo: string;
  pr_number: number;
  title: string;
  body: string;
  state: string;
  author: string;
  base_branch: string;
  head_branch: string;
  head_sha: string;
  html_url: string;
  changed_files_count: number;
  additions: number;
  deletions: number;
}

export interface Finding {
  title: string;
  severity: Severity;
  file: string;
  line: number | null;
  category: string;
  evidence: string;
  recommendation: string;
  verified: boolean;
  sources: string[];
}

export interface AgentExecutionRecord {
  agent_name: string;
  base_url: string;
  card_url: string | null;
  skills: string[];
  status: AgentStatus;
  latency_ms: number;
  summary: string;
  findings_count: number;
  dropped_unverified_count: number;
  files_inspected: string[];
  error: string | null;
}

export interface ExecutionTrace {
  trace_id: string;
  pr_url: string;
  owner: string;
  repo: string;
  pr_number: number;
  head_sha: string;
  skipped_files: string[];
  diff_truncated: boolean;
  total_duration_ms: number;
  agents: AgentExecutionRecord[];
}

export type GuidelineStatus = "pass" | "fail" | "unknown";

export interface GuidelineCheck {
  rule: string;
  status: GuidelineStatus;
  guideline_quote: string;
  evidence: string;
  note: string;
  verified: boolean;
}

export interface GuidelinesResult {
  agent: string;
  found: boolean;
  file_path: string | null;
  ref_used: string | null;
  summary: string;
  checks: GuidelineCheck[];
  dropped_unverified_count: number;
}

export interface ReviewReport {
  pr_metadata: PRMetadata;
  overall_status: OverallStatus | string;
  summary: string;
  findings: Finding[];
  guidelines?: GuidelinesResult | null;
  severity_counts: Partial<Record<Severity, number>> & Record<string, number>;
  trace: ExecutionTrace;
  markdown_report: string;
}
