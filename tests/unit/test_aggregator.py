from __future__ import annotations

from pr_intelligence.orchestrator.aggregator import (
    build_review_report,
    compute_overall_status,
    count_severities,
    deduplicate_findings,
)
from pr_intelligence.schemas.pr import PRMetadata
from pr_intelligence.schemas.report import (
    AgentExecutionRecord,
    AgentStatus,
    ExecutionTrace,
)
from pr_intelligence.schemas.review import AgentReviewResult, Finding, Severity


def _metadata() -> PRMetadata:
    return PRMetadata(
        owner="acme",
        repo="demo",
        pr_number=12,
        title="Refactor auth lookup",
        state="open",
        author="alice",
        base_branch="main",
        head_branch="feat/auth",
        head_sha="abcdef123456",
        html_url="https://github.com/acme/demo/pull/12",
        changed_files_count=2,
        additions=10,
        deletions=3,
    )


def _trace(agents: list[AgentExecutionRecord], *, truncated: bool = False) -> ExecutionTrace:
    return ExecutionTrace(
        trace_id="trace-agg-1",
        pr_url="https://github.com/acme/demo/pull/12",
        owner="acme",
        repo="demo",
        pr_number=12,
        head_sha="abcdef123456",
        skipped_files=["uv.lock"],
        diff_truncated=truncated,
        total_duration_ms=42.5,
        agents=agents,
    )


def test_dedup_keeps_distinct_bugs_with_same_title_separate() -> None:
    reviews = [
        AgentReviewResult(
            agent="code-review-agent",
            summary="Two null checks missing.",
            findings=[
                Finding(
                    title="Missing null check",
                    severity=Severity.MEDIUM,
                    file="auth.py",
                    line=10,
                    category="edge_case",
                    evidence="return user.name.lower()",
                    recommendation="Guard against user being None.",
                    verified=True,
                ),
                Finding(
                    title="Missing null check",
                    severity=Severity.MEDIUM,
                    file="auth.py",
                    line=12,
                    category="edge_case",
                    evidence="return token.exp > now",
                    recommendation="Guard against token being None.",
                    verified=True,
                ),
            ],
        )
    ]

    result = deduplicate_findings(reviews)
    assert len(result) == 2


def test_dedup_merges_same_evidence_different_titles_and_keeps_highest_severity() -> None:
    reviews = [
        AgentReviewResult(
            agent="code-review-agent",
            summary="Input bug.",
            findings=[
                Finding(
                    title="Unvalidated user input in query",
                    severity=Severity.MEDIUM,
                    file="./src/db.py",
                    line=42,
                    category="logic",
                    evidence='cursor.execute(f"SELECT * FROM users WHERE id={uid}")',
                    recommendation="Validate uid.",
                    verified=True,
                )
            ],
        ),
        AgentReviewResult(
            agent="security-agent",
            summary="SQLi.",
            findings=[
                Finding(
                    title="SQL injection vulnerability",
                    severity=Severity.CRITICAL,
                    file="src/db.py",
                    line=43,
                    category="injection",
                    evidence='cursor.execute(f"SELECT * FROM users WHERE id={uid}")',
                    recommendation="Use parameterized SQL queries to prevent injection.",
                    verified=True,
                )
            ],
        ),
    ]

    result = deduplicate_findings(reviews)
    assert len(result) == 1
    assert result[0].severity == Severity.CRITICAL
    assert result[0].sources == ["code-review-agent", "security-agent"]
    assert "parameterized" in result[0].recommendation


def test_dedup_does_not_merge_empty_evidence_and_sorts_by_severity() -> None:
    reviews = [
        AgentReviewResult(
            agent="code-review-agent",
            summary="Low item.",
            findings=[
                Finding(
                    title="Same title",
                    severity=Severity.LOW,
                    file="a.py",
                    line=5,
                    category="maintainability",
                    evidence="",
                    recommendation="Fix 1.",
                    verified=True,
                )
            ],
        ),
        AgentReviewResult(
            agent="security-agent",
            summary="High item.",
            findings=[
                Finding(
                    title="Same title",
                    severity=Severity.HIGH,
                    file="a.py",
                    line=5,
                    category="configuration",
                    evidence="",
                    recommendation="Fix 2.",
                    verified=True,
                )
            ],
        ),
    ]

    result = deduplicate_findings(reviews)
    assert len(result) == 2
    assert [f.severity for f in result] == [Severity.HIGH, Severity.LOW]


def test_overall_status_and_markdown_report() -> None:
    ok_rec = AgentExecutionRecord(
        agent_name="code-review-agent",
        base_url="http://127.0.0.1:8001",
        status=AgentStatus.COMPLETED,
        latency_ms=10.0,
        findings_count=1,
    )
    fail_rec = AgentExecutionRecord(
        agent_name="security-agent",
        base_url="http://127.0.0.1:8002",
        status=AgentStatus.TIMED_OUT,
        latency_ms=60.0,
        error="Timed out",
    )

    assert compute_overall_status([]) == "failed"
    assert compute_overall_status([fail_rec]) == "failed"
    assert compute_overall_status([ok_rec, fail_rec]) == "partial"
    assert compute_overall_status([ok_rec]) == "complete"

    reviews = [
        AgentReviewResult(
            agent="code-review-agent",
            summary="One bug.",
            findings=[
                Finding(
                    title="Off-by-one error",
                    severity=Severity.HIGH,
                    file="a.py",
                    line=10,
                    category="logic",
                    evidence="range(len(items) + 1)",
                    recommendation="Use range(len(items)).",
                    verified=True,
                )
            ],
        )
    ]
    report = build_review_report(
        metadata=_metadata(),
        trace=_trace([ok_rec, fail_rec], truncated=True),
        reviews=reviews,
    )

    assert report.overall_status == "partial"
    assert report.severity_counts == count_severities(report.findings)
    assert report.severity_counts["high"] == 1
    assert "truncated" in report.markdown_report.lower()
    assert "`uv.lock`" in report.markdown_report
    assert "Timed out" in report.markdown_report
    assert "Does not run tests" in report.markdown_report
