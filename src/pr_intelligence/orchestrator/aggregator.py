from __future__ import annotations

import re

from pr_intelligence.schemas.pr import PRMetadata
from pr_intelligence.schemas.report import (
    AgentExecutionRecord,
    AgentStatus,
    ExecutionTrace,
    ReviewReport,
)
from pr_intelligence.schemas.review import (
    AgentReviewResult,
    Finding,
    GuidelinesResult,
    Severity,
)

SEVERITY_ORDER: tuple[Severity, ...] = (
    Severity.CRITICAL,
    Severity.HIGH,
    Severity.MEDIUM,
    Severity.LOW,
    Severity.INFORMATIONAL,
)
SEVERITY_RANK: dict[Severity, int] = {
    severity: idx for idx, severity in enumerate(SEVERITY_ORDER)
}

_TOKEN_RE = re.compile(r"[a-z0-9_]{2,}")
_STOPWORDS = frozenset({"the", "and", "for", "with", "from", "into", "not", "this", "that"})


def _normalize_path(path: str) -> str:
    normalized = path.strip().replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized.lstrip("/")


def _title_tokens(title: str) -> set[str]:
    return {
        tok for tok in _TOKEN_RE.findall(title.lower()) if tok not in _STOPWORDS
    }


def _normalize_text(text: str) -> str:
    return " ".join(text.split()).lower()


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _are_duplicates(a: Finding, b: Finding, line_window: int = 2) -> bool:
    # 1. Must be in the same file
    if _normalize_path(a.file) != _normalize_path(b.file):
        return False

    # 2. Must be close in line number (or both whole-file)
    if a.line is None and b.line is None:
        lines_close = True
    elif a.line is not None and b.line is not None:
        lines_close = abs(a.line - b.line) <= line_window
    else:
        lines_close = False

    if not lines_close:
        return False

    # 3. Require matching quoted evidence — NEVER merge purely on similar titles
    ev_a = _normalize_text(a.evidence)
    ev_b = _normalize_text(b.evidence)
    if not ev_a or not ev_b:
        return False

    if ev_a == ev_b or ev_a in ev_b or ev_b in ev_a:
        return True

    ev_overlap = _jaccard(_title_tokens(ev_a), _title_tokens(ev_b))
    title_overlap = _jaccard(_title_tokens(a.title), _title_tokens(b.title))
    return ev_overlap >= 0.7 and title_overlap >= 0.3


def _merge_findings(existing: Finding, incoming: Finding) -> Finding:
    primary, secondary = (
        (incoming, existing)
        if SEVERITY_RANK[incoming.severity] < SEVERITY_RANK[existing.severity]
        else (existing, incoming)
    )
    merged_sources = list(dict.fromkeys([*existing.sources, *incoming.sources]))
    evidence = (
        primary.evidence
        if len(primary.evidence) >= len(secondary.evidence)
        else secondary.evidence
    )
    recommendation = (
        primary.recommendation
        if len(primary.recommendation) >= len(secondary.recommendation)
        else secondary.recommendation
    )
    return primary.model_copy(
        update={
            "evidence": evidence,
            "recommendation": recommendation,
            "verified": existing.verified or incoming.verified,
            "sources": merged_sources,
        }
    )


def deduplicate_findings(reviews: list[AgentReviewResult]) -> list[Finding]:
    """Merge overlapping findings across agents and sort by severity, file, line."""
    merged: list[Finding] = []

    for review in reviews:
        for finding in review.findings:
            tagged = finding.model_copy(
                update={
                    "sources": list(dict.fromkeys([*finding.sources, review.agent]))
                }
            )
            match_idx: int | None = None
            for idx, existing in enumerate(merged):
                if _are_duplicates(existing, tagged):
                    match_idx = idx
                    break

            if match_idx is None:
                merged.append(tagged)
            else:
                merged[match_idx] = _merge_findings(merged[match_idx], tagged)

    merged.sort(
        key=lambda f: (
            SEVERITY_RANK[f.severity],
            _normalize_path(f.file),
            f.line or 0,
        )
    )
    return merged


def compute_overall_status(agent_records: list[AgentExecutionRecord]) -> str:
    """Summarize execution health only (never a merge verdict)."""
    if not agent_records:
        return "failed"
    completed = sum(1 for r in agent_records if r.status == AgentStatus.COMPLETED)
    if completed == 0:
        return "failed"
    if completed == len(agent_records):
        return "complete"
    return "partial"


def count_severities(findings: list[Finding]) -> dict[str, int]:
    counts = {sev.value: 0 for sev in SEVERITY_ORDER}
    for finding in findings:
        counts[finding.severity.value] += 1
    return counts


def _build_summary(
    overall_status: str,
    findings: list[Finding],
    agent_records: list[AgentExecutionRecord],
) -> str:
    completed = sum(1 for r in agent_records if r.status == AgentStatus.COMPLETED)
    total = len(agent_records)
    return (
        f"Execution status: {overall_status} ({completed}/{total} agents completed). "
        f"Identified {len(findings)} deduplicated finding(s)."
    )


def render_markdown_report(
    metadata: PRMetadata,
    overall_status: str,
    summary: str,
    findings: list[Finding],
    severity_counts: dict[str, int],
    trace: ExecutionTrace,
    guidelines: GuidelinesResult | None = None,
) -> str:
    """Render a portfolio-ready Markdown review report."""
    lines: list[str] = [
        f"# PR Intelligence Report — {metadata.owner}/{metadata.repo}#{metadata.pr_number}",
        "",
        f"**Title:** {metadata.title}  ",
        f"**URL:** {metadata.html_url}  ",
        f"**Branches:** `{metadata.head_branch}` → `{metadata.base_branch}` (`{metadata.head_sha[:8]}`)  ",
        f"**Execution Status:** `{overall_status}`  ",
        f"**Trace ID:** `{trace.trace_id}` ({trace.total_duration_ms:.1f} ms)",
        "",
        summary,
        "",
    ]

    if trace.diff_truncated:
        lines.append("> **Note:** PR diff was truncated to stay within context budget.")
        lines.append("")
    if trace.skipped_files:
        lines.append(
            f"**Skipped files:** {', '.join(f'`{p}`' for p in trace.skipped_files)}"
        )
        lines.append("")

    lines.extend(
        [
            "## Severity Counts",
            "",
            "| Severity | Count |",
            "| --- | ---: |",
        ]
    )
    for sev in SEVERITY_ORDER:
        lines.append(f"| {sev.value} | {severity_counts.get(sev.value, 0)} |")

    lines.extend(
        [
            "",
            "## Agent Execution Trace",
            "",
            "| Agent | Status | Latency (ms) | Findings | Dropped | Error |",
            "| --- | --- | ---: | ---: | ---: | --- |",
        ]
    )
    for rec in trace.agents:
        err = (rec.error or "").replace("\n", " ").replace("|", "/")
        lines.append(
            f"| {rec.agent_name} | `{rec.status.value}` | {rec.latency_ms:.1f} | "
            f"{rec.findings_count} | {rec.dropped_unverified_count} | {err or '—'} |"
        )

    if guidelines is not None:
        lines.extend(["", "## Contribution Guidelines", ""])
        if not guidelines.found:
            lines.append(guidelines.summary)
        else:
            ref_info = f" (`{guidelines.ref_used}`)" if guidelines.ref_used else ""
            lines.append(f"**Source:** `{guidelines.file_path}`{ref_info}  ")
            lines.append(guidelines.summary)
            lines.append("")
            if not guidelines.checks:
                lines.append("No verifiable contribution rules extracted.")
            else:
                lines.extend(
                    [
                        "| Rule | Status | Evidence | Note |",
                        "| --- | --- | --- | --- |",
                    ]
                )
                for check in guidelines.checks:
                    rule = check.rule.replace("\n", " ").replace("|", "/")
                    evidence = check.evidence.replace("\n", " ").replace("|", "/")
                    note = check.note.replace("\n", " ").replace("|", "/")
                    lines.append(
                        f"| {rule} | `{check.status.value}` | {evidence} | {note} |"
                    )

    lines.extend(["", "## Findings", ""])
    if not findings:
        lines.append("No verified findings reported by completed agents.")
    else:
        for sev in SEVERITY_ORDER:
            grouped = [f for f in findings if f.severity == sev]
            if not grouped:
                continue
            lines.append(f"### {sev.value.capitalize()} ({len(grouped)})")
            lines.append("")
            for f in grouped:
                location = f"`{f.file}:{f.line}`" if f.line is not None else f"`{f.file}`"
                sources = ", ".join(f"`{s}`" for s in f.sources)
                verified_label = "verified" if f.verified else "unverified"
                lines.extend(
                    [
                        f"#### {f.title}",
                        f"- **Location:** {location} | **Category:** `{f.category}` | **Status:** `{verified_label}`",
                        f"- **Reported by:** {sources or '—'}",
                        "- **Evidence:**",
                        "```text",
                        f.evidence,
                        "```",
                        f"- **Recommendation:** {f.recommendation}",
                        "",
                    ]
                )

    disclaimer = (
        "*Read-only automated review report. Checks contribution guidelines from the base branch. Does not run tests or check CI.*"
        if guidelines is not None and guidelines.found
        else "*Read-only automated review report. Does not run tests, check CI, or validate contribution guidelines.*"
    )
    lines.extend(["---", disclaimer])
    return "\n".join(lines)


def build_review_report(
    *,
    metadata: PRMetadata,
    trace: ExecutionTrace,
    reviews: list[AgentReviewResult],
    guidelines: GuidelinesResult | None = None,
) -> ReviewReport:
    """Assemble the final consolidated ReviewReport."""
    findings = deduplicate_findings(reviews)
    severity_counts = count_severities(findings)
    overall_status = compute_overall_status(trace.agents)
    summary = _build_summary(overall_status, findings, trace.agents)
    markdown_report = render_markdown_report(
        metadata=metadata,
        overall_status=overall_status,
        summary=summary,
        findings=findings,
        severity_counts=severity_counts,
        trace=trace,
        guidelines=guidelines,
    )
    return ReviewReport(
        pr_metadata=metadata,
        overall_status=overall_status,
        summary=summary,
        guidelines=guidelines,
        findings=findings,
        severity_counts=severity_counts,
        trace=trace,
        markdown_report=markdown_report,
    )