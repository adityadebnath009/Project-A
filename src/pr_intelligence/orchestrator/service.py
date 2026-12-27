import time
import uuid

import httpx

from pr_intelligence.config import Settings, get_settings
from pr_intelligence.logging import get_logger, log_event
from pr_intelligence.orchestrator.aggregator import build_review_report
from pr_intelligence.orchestrator.client import delegate_reviews
from pr_intelligence.orchestrator.discovery import discover_agents
from pr_intelligence.orchestrator.parser import parse_pr_url
from pr_intelligence.schemas.report import ExecutionTrace, ReviewReport
from pr_intelligence.schemas.review import ReviewTaskInput
from pr_intelligence.shared.mcp_client import GitHubMCPClient


async def review_pr(pr_url:str,
                    *,
                    settings: Settings | None = None,
                    mcp_client: GitHubMCPClient | None = None,
                    httpx_clients: dict[str, httpx.AsyncClient] | None = None) -> ReviewReport:
    resolved_settings = settings or get_settings()
    resolved_mcp = mcp_client or GitHubMCPClient(resolved_settings.mcp_server_url)


    logger = get_logger(
        "orchestrator"
    )
    trace_id = str(uuid.uuid4())
    start = time.perf_counter()

    parsed = parse_pr_url(pr_url)

    log_event(logger,
                "review_started",
                trace_id=trace_id,
                owner=parsed.owner,
                repo=parsed.repo,
                pr_number=parsed.pr_number,
              )

        # Fetch PR metadata and diff once via the shared GitHub MCP Server
    metadata = await resolved_mcp.get_pull_request(
        parsed.owner, parsed.repo, parsed.pr_number
    )
    diff = await resolved_mcp.get_pr_diff(
        parsed.owner, parsed.repo, parsed.pr_number
    )
    # Discover specialist agents dynamically via A2A Agent Cards
    discovered, unavailable = await discover_agents(
        resolved_settings.parsed_specialist_urls(),
        timeout_seconds=min(resolved_settings.agent_timeout_seconds, 10.0),
        httpx_clients=httpx_clients,
    )
    task_input = ReviewTaskInput(
        owner=parsed.owner,
        repo=parsed.repo,
        pr_number=parsed.pr_number,
        trace_id=trace_id,
        metadata=metadata,
        diff=diff,
    )
    if discovered:
        records, reviews, guidelines = await delegate_reviews(
            discovered,
            task_input=task_input,
            timeout_seconds=resolved_settings.agent_timeout_seconds,
            httpx_clients=httpx_clients,
        )
    else:
        records, reviews, guidelines = [], [], None
    total_duration_ms = round((time.perf_counter() - start) * 1000, 1)
    trace = ExecutionTrace(
        trace_id=trace_id,
        pr_url=pr_url.strip(),
        owner=parsed.owner,
        repo=parsed.repo,
        pr_number=parsed.pr_number,
        head_sha=metadata.head_sha,
        skipped_files=diff.skipped_files,
        diff_truncated=diff.truncated,
        total_duration_ms=total_duration_ms,
        agents=[*unavailable, *records],
    )
    report = build_review_report(
        metadata=metadata,
        trace=trace,
        reviews=reviews,
        guidelines=guidelines,
    )
    log_event(
        logger,
        "review_finished",
        trace_id=trace_id,
        overall_status=report.overall_status,
        findings_count=len(report.findings),
        total_duration_ms=total_duration_ms,
    )
    return report


