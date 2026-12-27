import { useMemo, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Check, Copy, Download, ExternalLink } from "lucide-react";
import { TerminalWindow } from "../components/TerminalWindow";
import {
  AGENT_STATUS_META,
  SEVERITY_META,
  SEVERITY_ORDER,
  downloadTextFile,
  formatDurationSeconds,
  formatLatencyMs,
  formatPortPath,
  overallStatusClass,
  shortId,
} from "../lib/format";
import type { GuidelineStatus, ReviewReport, Severity } from "../types/report";

interface ReviewResultsProps {
  report: ReviewReport;
}

type ActiveTab = "findings" | "markdown" | "json" | "guidelines";
type SeverityFilter = "all" | Severity;

const GUIDELINE_STATUS_META: Record<
  GuidelineStatus,
  { label: string; textClass: string; borderClass: string }
> = {
  pass: {
    label: "[pass]",
    textClass: "text-[#4ade80]",
    borderClass: "border-l-[#4ade80]",
  },
  fail: {
    label: "[fail]",
    textClass: "text-[#f87171]",
    borderClass: "border-l-[#f87171]",
  },
  unknown: {
    label: "[unknown]",
    textClass: "text-[#fbbf24]",
    borderClass: "border-l-[#fbbf24]",
  },
};

export function ReviewResults({ report }: ReviewResultsProps) {
  const [activeTab, setActiveTab] = useState<ActiveTab>("findings");
  const [activeFilter, setActiveFilter] = useState<SeverityFilter>("all");
  const [selectedIndex, setSelectedIndex] = useState<number>(0);
  const [copiedKey, setCopiedKey] = useState<"md" | "json" | null>(null);

  const {
    pr_metadata: meta,
    trace,
    findings,
    guidelines,
    severity_counts: counts,
  } = report;

  const guidelineCounts = useMemo(() => {
    const tally = { pass: 0, fail: 0, unknown: 0 };
    for (const check of guidelines?.checks ?? []) {
      tally[check.status] += 1;
    }
    return tally;
  }, [guidelines]);

  const filteredFindings = useMemo(() => {
    const indexed = findings.map((finding, idx) => ({ finding, idx }));
    if (activeFilter === "all") return indexed;
    return indexed.filter((item) => item.finding.severity === activeFilter);
  }, [findings, activeFilter]);

  const activeEntry =
    filteredFindings.find((item) => item.idx === selectedIndex) ??
    filteredFindings[0] ??
    null;

  const totalDropped = trace.agents.reduce(
    (sum, agent) => sum + agent.dropped_unverified_count,
    0
  );

  const jsonPayload = useMemo(
    () => JSON.stringify(report, null, 2),
    [report]
  );

  const exportBaseName = `${meta.owner}-${meta.repo}-${meta.pr_number}-review`;

  async function handleCopy(text: string, key: "md" | "json") {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      window.setTimeout(() => {
        setCopiedKey((current) => (current === key ? null : current));
      }, 1800);
    } catch {
      // Clipboard API may be unavailable in restricted contexts.
    }
  }

  function handleSelectFilter(filter: SeverityFilter) {
    setActiveFilter(filter);
    const nextMatch =
      filter === "all"
        ? 0
        : findings.findIndex((item) => item.severity === filter);
    setSelectedIndex(nextMatch >= 0 ? nextMatch : 0);
  }

  return (
    <div className="mx-auto w-full max-w-[1280px] space-y-6 px-6 pt-24 pb-12 lg:px-20">
      {/* 1. Terminal PR Command & Header Panel */}
      <TerminalWindow
        headerBgClass="bg-[#17181a]"
        rightSlot={
          <>
            <span
              className={`font-label rounded-[4px] border border-hairline bg-[#0f0f0f] px-2 py-0.5 text-xs ${overallStatusClass(
                report.overall_status
              )}`}
            >
              status: {report.overall_status}
            </span>
            <button
              className="font-label cursor-pointer rounded-[4px] border border-hairline px-2.5 py-1 text-xs text-[#f2f3f5] transition-all duration-150 hover:bg-[#1f2023] active:scale-95"
              onClick={() =>
                downloadTextFile(
                  `${exportBaseName}.json`,
                  jsonPayload,
                  "application/json"
                )
              }
              type="button"
            >
              export.json
            </button>
          </>
        }
        title={
          <span className="inline-flex items-center gap-1.5">
            <span className="text-[#dafa9c]">$</span>
            <span className="text-[#f2f3f5]">pr-review {trace.pr_url}</span>
          </span>
        }
      >
        <div className="space-y-3 p-6">
          <div className="flex items-start justify-between gap-4">
            <h1 className="font-headline flex flex-wrap items-center gap-2.5 text-[28px] leading-[1.2] font-medium text-[#f2f3f5]">
              <span>{meta.title}</span>
              <a
                className="inline-flex items-center text-[#90949c] transition-colors duration-150 hover:text-[#f2f3f5]"
                href={meta.html_url}
                rel="noopener noreferrer"
                target="_blank"
                title="Open PR on GitHub"
              >
                <ExternalLink aria-hidden="true" className="h-[18px] w-[18px]" />
                <span className="sr-only">Open PR on GitHub</span>
              </a>
            </h1>
          </div>

          <div className="font-label flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[13px] text-[#90949c]">
            <span className="text-[#f2f3f5]">
              {meta.owner}/{meta.repo}#{meta.pr_number}
            </span>
            <span>·</span>
            <span>
              {meta.head_branch} → {meta.base_branch}
            </span>
            <span>·</span>
            <span>{shortId(meta.head_sha)}</span>
            <span>·</span>
            <span>
              <span className="text-[#4ade80]">+{meta.additions}</span> /{" "}
              <span className="text-[#f87171]">-{meta.deletions}</span>
            </span>
            <span>·</span>
            <span>{formatDurationSeconds(trace.total_duration_ms)}</span>
            <span>·</span>
            <span>trace {shortId(trace.trace_id)}</span>
          </div>
        </div>
      </TerminalWindow>

      {/* 2. Agent Execution Trace Strip */}
      <section
        aria-label="Agent execution trace"
        className="grid grid-cols-1 gap-6 md:grid-cols-2"
      >
        {trace.agents.map((agent) => {
          const statusMeta =
            AGENT_STATUS_META[agent.status] ?? AGENT_STATUS_META.failed;
          return (
            <div
              key={`${agent.agent_name}-${agent.base_url}`}
              className="flex flex-col justify-between gap-3 rounded-[6px] border border-hairline bg-[#17181a] p-5"
            >
              <div className="flex items-center justify-between gap-3">
                <span className="font-label text-sm font-medium text-[#f2f3f5]">
                  {agent.agent_name}
                </span>
                <span
                  className={`font-label flex shrink-0 items-center gap-1 text-xs ${statusMeta.textClass}`}
                >
                  <span>{statusMeta.symbol}</span>
                  <span>{statusMeta.label}</span>
                </span>
              </div>

              <div className="font-label text-[13px] text-[#f2f3f5]">
                {formatLatencyMs(agent.latency_ms)} · {agent.findings_count}{" "}
                findings · {agent.dropped_unverified_count} dropped
              </div>

              {agent.error ? (
                <div className="font-label rounded-[4px] border border-[#f87171]/40 bg-[#0f0f0f] px-3 py-2 text-xs leading-relaxed text-[#f87171] break-words">
                  {agent.error}
                </div>
              ) : null}

              <div className="font-label border-t border-hairline pt-2 text-xs text-[#90949c]">
                skill:{" "}
                {agent.skills.length > 0 ? agent.skills.join(", ") : "none"} ·{" "}
                {formatPortPath(agent.base_url)}
              </div>
            </div>
          );
        })}
      </section>

      {/* Optional skipped files / truncated diff notice */}
      {trace.diff_truncated || trace.skipped_files.length > 0 ? (
        <div className="font-label flex flex-wrap items-center gap-x-4 gap-y-1 rounded-[6px] border border-[#fbbf24]/40 bg-[#17181a] px-4 py-3 text-xs text-[#fbbf24]">
          {trace.diff_truncated ? (
            <span>diff_truncated: true (context budget reached)</span>
          ) : null}
          {trace.skipped_files.length > 0 ? (
            <span>
              skipped_files: {trace.skipped_files.length} (
              {trace.skipped_files.slice(0, 5).join(", ")}
              {trace.skipped_files.length > 5 ? ", ..." : ""})
            </span>
          ) : null}
        </div>
      ) : null}

      {/* 3. Terminal Tab & Filter Bar */}
      <section className="flex flex-col justify-between gap-4 border-b border-hairline pb-3 sm:flex-row sm:items-center">
        <div className="flex flex-wrap items-center gap-6" role="tablist">
          {(
            [
              { id: "findings", label: `[1] findings (${findings.length})` },
              { id: "markdown", label: "[2] markdown" },
              { id: "json", label: "[3] json" },
              ...(guidelines
                ? [
                    {
                      id: "guidelines" as const,
                      label: `[4] guidelines (${guidelines.checks.length})`,
                    },
                  ]
                : []),
            ] as const
          ).map((tab) => {
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                aria-selected={isActive}
                className={`font-label -mb-[13px] cursor-pointer border-b-2 pb-3 text-[13px] transition-colors duration-150 ${
                  isActive
                    ? "border-[#dafa9c] text-[#f2f3f5]"
                    : "border-transparent text-[#90949c] hover:text-[#f2f3f5]"
                }`}
                onClick={() => setActiveTab(tab.id)}
                role="tab"
                type="button"
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        {activeTab === "findings" ? (
          <div className="flex flex-wrap items-center gap-2">
            <button
              className={`font-label cursor-pointer rounded-[4px] border border-hairline px-2.5 py-1 text-[13px] transition-colors duration-150 ${
                activeFilter === "all"
                  ? "bg-[#1f2023] text-[#f2f3f5]"
                  : "text-[#90949c] hover:bg-[#1f2023]/60 hover:text-[#f2f3f5]"
              }`}
              onClick={() => handleSelectFilter("all")}
              type="button"
            >
              all:{findings.length}
            </button>
            {SEVERITY_ORDER.map((sev) => {
              const metaSev = SEVERITY_META[sev];
              const count = counts[sev] ?? 0;
              const isSelected = activeFilter === sev;
              const colorClass = count > 0 ? metaSev.textClass : "text-[#90949c]";
              return (
                <button
                  key={sev}
                  className={`font-label cursor-pointer rounded-[4px] border border-hairline px-2.5 py-1 text-[13px] transition-colors duration-150 ${
                    isSelected
                      ? `bg-[#1f2023] ${colorClass}`
                      : `${colorClass} hover:bg-[#1f2023]/60 hover:text-[#f2f3f5]`
                  }`}
                  onClick={() => handleSelectFilter(sev)}
                  type="button"
                >
                  {metaSev.shortLabel}:{count}
                </button>
              );
            })}
          </div>
        ) : null}
      </section>

      {/* 4. Tab 1: Split Terminal Findings Pane */}
      {activeTab === "findings" ? (
        findings.length === 0 ? (
          <section className="rounded-[6px] border border-hairline bg-[#17181a] p-8">
            <div className="font-label mb-2 text-sm text-[#f2f3f5]">
              No verified findings reported.
            </div>
            <p className="font-body text-sm leading-relaxed text-[#90949c]">
              {report.summary}
              {totalDropped > 0
                ? ` (${totalDropped} unverified candidate finding(s) were dropped by the deterministic verifier.)`
                : ""}
            </p>
          </section>
        ) : (
          <section className="grid grid-cols-1 items-start gap-6 lg:grid-cols-12">
            {/* Left pane: findings list */}
            <div className="divide-y divide-hairline overflow-hidden rounded-[6px] border border-hairline bg-[#17181a] lg:col-span-5">
              {filteredFindings.length === 0 ? (
                <div className="font-label p-6 text-xs text-[#90949c]">
                  No findings match filter &quot;{activeFilter}&quot;.
                </div>
              ) : (
                filteredFindings.map(({ finding, idx }) => {
                  const sev = SEVERITY_META[finding.severity];
                  const isSelected = activeEntry?.idx === idx;
                  const location = finding.line
                    ? `${finding.file}:${finding.line}`
                    : finding.file;
                  return (
                    <button
                      key={`${finding.file}-${finding.line ?? "x"}-${idx}`}
                      className={`w-full cursor-pointer border-l-2 px-5 py-4 text-left transition-colors duration-150 ${
                        isSelected
                          ? "border-l-[#dafa9c] bg-[#1f2023]"
                          : "border-l-transparent bg-[#17181a] hover:bg-[#1f2023]/60"
                      }`}
                      onClick={() => setSelectedIndex(idx)}
                      type="button"
                    >
                      <div className="mb-1.5 text-sm leading-snug font-medium text-[#f2f3f5]">
                        <span className={`font-label mr-1.5 ${sev.textClass}`}>
                          {sev.bracketLabel}
                        </span>
                        <span>{finding.title}</span>
                      </div>
                      <div className="font-label truncate text-xs text-[#90949c]">
                        {location}
                      </div>
                    </button>
                  );
                })
              )}
            </div>

            {/* Right pane: detail */}
            <div className="space-y-6 rounded-[6px] border border-hairline bg-[#17181a] p-6 sm:p-8 lg:col-span-7">
              {activeEntry ? (
                (() => {
                  const f = activeEntry.finding;
                  const sev = SEVERITY_META[f.severity];
                  const evidenceLine =
                    f.line !== null
                      ? `${String(f.line).padStart(3, " ")} | ${f.evidence}`
                      : f.evidence;
                  return (
                    <>
                      <div className="space-y-4">
                        <h2 className="font-headline text-2xl leading-snug font-medium text-[#f2f3f5]">
                          {f.title}
                        </h2>

                        <div className="font-label flex flex-wrap items-center gap-2 text-xs text-[#90949c]">
                          <span className={sev.textClass}>
                            {sev.bracketLabel}
                          </span>
                          <span>·</span>
                          <span
                            className={
                              f.verified ? "text-[#4ade80]" : "text-[#fbbf24]"
                            }
                          >
                            {f.verified ? "[✓ verified]" : "[unverified]"}
                          </span>
                          <span>·</span>
                          <span>category: {f.category}</span>
                          {f.sources.length > 0 ? (
                            <>
                              <span>·</span>
                              <span>src: {f.sources.join(", ")}</span>
                            </>
                          ) : null}
                        </div>

                        <div className="font-label pt-1 text-xs text-[#90949c]">
                          file: <span className="text-[#f2f3f5]">{f.file}</span>
                          {f.line !== null ? (
                            <>
                              {" "}
                              · line:{" "}
                              <span className="text-[#f2f3f5]">{f.line}</span>
                            </>
                          ) : null}
                        </div>
                      </div>

                      <div className="space-y-2">
                        <div className="font-label text-xs text-[#90949c]">
                          evidence (verbatim from diff)
                        </div>
                        <div className="overflow-x-auto rounded-[4px] border border-hairline bg-[#0f0f0f] p-4">
                          <code className="font-label whitespace-pre text-[13px] leading-relaxed text-[#4ade80]">
                            {evidenceLine}
                          </code>
                        </div>
                      </div>

                      <div className="space-y-2">
                        <div className="font-label text-xs text-[#90949c]">
                          recommendation
                        </div>
                        <p className="font-body text-base leading-[1.6] text-[#f2f3f5]">
                          {f.recommendation}
                        </p>
                      </div>
                    </>
                  );
                })()
              ) : (
                <div className="font-label text-xs text-[#90949c]">
                  Select a finding on the left to inspect its verified evidence.
                </div>
              )}
            </div>
          </section>
        )
      ) : null}

      {/* Tab 2: Markdown View */}
      {activeTab === "markdown" ? (
        <section className="overflow-hidden rounded-[6px] border border-hairline bg-[#17181a]">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline bg-[#1f2023] px-4 py-2.5">
            <span className="font-label text-xs text-[#90949c]">
              {exportBaseName}.md
            </span>
            <div className="flex items-center gap-2">
              <button
                className="font-label inline-flex cursor-pointer items-center gap-1.5 rounded-[4px] border border-hairline bg-[#0f0f0f] px-2.5 py-1 text-xs text-[#f2f3f5] transition-colors duration-150 hover:bg-[#17181a]"
                onClick={() => handleCopy(report.markdown_report, "md")}
                type="button"
              >
                {copiedKey === "md" ? (
                  <>
                    <Check aria-hidden="true" className="h-3.5 w-3.5 text-[#4ade80]" />
                    Copied
                  </>
                ) : (
                  <>
                    <Copy aria-hidden="true" className="h-3.5 w-3.5" />
                    Copy .md
                  </>
                )}
              </button>
              <button
                className="font-label inline-flex cursor-pointer items-center gap-1.5 rounded-[4px] border border-hairline bg-[#0f0f0f] px-2.5 py-1 text-xs text-[#f2f3f5] transition-colors duration-150 hover:bg-[#17181a]"
                onClick={() =>
                  downloadTextFile(
                    `${exportBaseName}.md`,
                    report.markdown_report,
                    "text/markdown"
                  )
                }
                type="button"
              >
                <Download aria-hidden="true" className="h-3.5 w-3.5" />
                Download .md
              </button>
            </div>
          </div>
          <div className="md-prose p-6 sm:p-8">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>
              {report.markdown_report}
            </ReactMarkdown>
          </div>
        </section>
      ) : null}

      {/* Tab 3: JSON View */}
      {activeTab === "json" ? (
        <section className="overflow-hidden rounded-[6px] border border-hairline bg-[#17181a]">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline bg-[#1f2023] px-4 py-2.5">
            <span className="font-label text-xs text-[#90949c]">
              {exportBaseName}.json
            </span>
            <div className="flex items-center gap-2">
              <button
                className="font-label inline-flex cursor-pointer items-center gap-1.5 rounded-[4px] border border-hairline bg-[#0f0f0f] px-2.5 py-1 text-xs text-[#f2f3f5] transition-colors duration-150 hover:bg-[#17181a]"
                onClick={() => handleCopy(jsonPayload, "json")}
                type="button"
              >
                {copiedKey === "json" ? (
                  <>
                    <Check aria-hidden="true" className="h-3.5 w-3.5 text-[#4ade80]" />
                    Copied
                  </>
                ) : (
                  <>
                    <Copy aria-hidden="true" className="h-3.5 w-3.5" />
                    Copy .json
                  </>
                )}
              </button>
              <button
                className="font-label inline-flex cursor-pointer items-center gap-1.5 rounded-[4px] border border-hairline bg-[#0f0f0f] px-2.5 py-1 text-xs text-[#f2f3f5] transition-colors duration-150 hover:bg-[#17181a]"
                onClick={() =>
                  downloadTextFile(
                    `${exportBaseName}.json`,
                    jsonPayload,
                    "application/json"
                  )
                }
                type="button"
              >
                <Download aria-hidden="true" className="h-3.5 w-3.5" />
                Download .json
              </button>
            </div>
          </div>
          <pre className="font-label max-h-[640px] overflow-auto bg-[#0f0f0f] p-6 text-[13px] leading-relaxed text-[#90949c]">
            {jsonPayload}
          </pre>
        </section>
      ) : null}

      {/* Tab 4: Contribution Guidelines */}
      {activeTab === "guidelines" && guidelines ? (
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-[6px] border border-hairline bg-[#17181a] px-5 py-4">
            <div className="space-y-1">
              <div className="font-label text-xs text-[#90949c]">
                {guidelines.found ? (
                  <>
                    source:{" "}
                    <span className="text-[#f2f3f5]">
                      {guidelines.file_path}
                    </span>
                    {guidelines.ref_used ? (
                      <>
                        {" "}
                        @{" "}
                        <span className="text-[#dafa9c]">
                          {guidelines.ref_used}
                        </span>
                      </>
                    ) : null}
                  </>
                ) : (
                  <span>contribution guidelines not found</span>
                )}
              </div>
              <p className="font-body text-sm text-[#f2f3f5]">
                {guidelines.summary}
              </p>
            </div>
            {guidelines.found ? (
              <div className="font-label flex flex-wrap items-center gap-3 text-xs">
                <span className="text-[#4ade80]">
                  pass:{guidelineCounts.pass}
                </span>
                <span className="text-[#f87171]">
                  fail:{guidelineCounts.fail}
                </span>
                <span className="text-[#fbbf24]">
                  unknown:{guidelineCounts.unknown}
                </span>
                {guidelines.dropped_unverified_count > 0 ? (
                  <span className="text-[#90949c]">
                    dropped:{guidelines.dropped_unverified_count}
                  </span>
                ) : null}
              </div>
            ) : null}
          </div>

          {guidelines.found && guidelines.checks.length > 0 ? (
            <div className="space-y-3">
              {guidelines.checks.map((check, idx) => {
                const statusMeta = GUIDELINE_STATUS_META[check.status];
                return (
                  <div
                    key={`${check.rule}-${idx}`}
                    className={`space-y-3 rounded-[6px] border border-hairline border-l-2 bg-[#17181a] p-5 ${statusMeta.borderClass}`}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <h3 className="font-body text-base font-medium text-[#f2f3f5]">
                        {check.rule}
                      </h3>
                      <div className="font-label flex shrink-0 items-center gap-2 text-xs">
                        <span className={statusMeta.textClass}>
                          {statusMeta.label}
                        </span>
                        {check.verified ? (
                          <span className="text-[#4ade80]">[✓ quoted]</span>
                        ) : null}
                      </div>
                    </div>

                    <div className="overflow-x-auto rounded-[4px] border border-hairline bg-[#0f0f0f] p-3">
                      <div className="font-label mb-1 text-[11px] text-[#90949c]">
                        guideline quote (verbatim from {guidelines.file_path})
                      </div>
                      <code className="font-label whitespace-pre-wrap text-xs leading-relaxed text-[#f2f3f5]">
                        {check.guideline_quote}
                      </code>
                    </div>

                    <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                      <div>
                        <div className="font-label mb-1 text-[11px] text-[#90949c]">
                          evidence
                        </div>
                        <p className="font-label text-xs leading-relaxed text-[#f2f3f5]">
                          {check.evidence}
                        </p>
                      </div>
                      <div>
                        <div className="font-label mb-1 text-[11px] text-[#90949c]">
                          note
                        </div>
                        <p className="font-body text-sm leading-relaxed text-[#90949c]">
                          {check.note}
                        </p>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
