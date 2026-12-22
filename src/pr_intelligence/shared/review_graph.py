from typing import Any, NotRequired, TypedDict

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from pr_intelligence.logging import get_logger, log_event
from pr_intelligence.schemas.pr import FileContent, PRDiff, PRMetadata
from pr_intelligence.schemas.review import (
    AgentReviewResult,
    ContextPlan,
    ContextRequest,
    RawAgentReviewResult,
    ReviewTaskInput,
)
from pr_intelligence.shared.llm import invoke_structured
from pr_intelligence.shared.mcp_client import GitHubMCPClient, MCPClientError
from pr_intelligence.shared.safety import UNTRUSTED_DATA_POLICY, fence_untrusted_content
from pr_intelligence.shared.verifier import verify_findings


class ReviewState(TypedDict):
    task_input: ReviewTaskInput
    metadata: NotRequired[PRMetadata]
    diff: NotRequired[PRDiff]
    context_requests: NotRequired[list[ContextRequest]]
    extra_files: NotRequired[list[FileContent]]
    raw_result: NotRequired[RawAgentReviewResult]
    final_result: NotRequired[AgentReviewResult]


def _require_metadata(state: ReviewState) -> PRMetadata:
    metadata = state.get("metadata")
    if metadata is None:
        raise RuntimeError("ReviewState missing 'metadata' (load_pr_context must run first)")
    return metadata


def _require_diff(state: ReviewState) -> PRDiff:
    diff = state.get("diff")
    if diff is None:
        raise RuntimeError("ReviewState missing 'diff' (load_pr_context must run first)")
    return diff


def _require_raw_result(state: ReviewState) -> RawAgentReviewResult:
    raw_result = state.get("raw_result")
    if raw_result is None:
        raise RuntimeError("ReviewState missing 'raw_result' (analyze must run first)")
    return raw_result


def _build_pr_context_prompt(
        metadata: PRMetadata,
        diff: PRDiff,
        extra_files: list[FileContent] | None = None
) -> str:

    
    sections: list[str] = [
        f"Repository: {metadata.owner}/{metadata.repo}",
        f"PR Number: {metadata.pr_number}",
        f"Branches: {metadata.head_branch} -> {metadata.base_branch}",
        f"Head SHA: {metadata.head_sha}",
        f"Changed files count: {metadata.changed_files_count}",
        f"Skipped files: {', '.join(diff.skipped_files) if diff.skipped_files else 'none'}",
        f"Diff truncated: {diff.truncated}",
        "",
        "Pull Request Title:",
        fence_untrusted_content("pr_title", metadata.title),
        "",
        "Pull Request Description:",
        fence_untrusted_content("pr_description", metadata.body or "(empty)"),
        "",
        "Changed File Diffs (new-file line numbers prefixed):",
    ]
    reviewable = [
        f for f in diff.files if f.skipped_reason is None and f.line_numbered_patch
    ]
    if not reviewable:
        sections.append("(no reviewable text diffs)")
    else:
        for changed in reviewable:
            sections.append(
                f"\nFile: {changed.filename} ({changed.status}, "
                f"+{changed.additions}/-{changed.deletions})"
            )
            sections.append(
                fence_untrusted_content(
                    f"diff:{changed.filename}",
                    changed.line_numbered_patch,
                )
            )

    if extra_files:
        sections.append("\nAdditional Fetched Context Files:")
        for fc in extra_files:
            label = f"file:{fc.path}@{fc.ref}"
            note = " (truncated)" if fc.truncated else ""
            sections.append(f"\nFile: {fc.path}{note}")
            sections.append(fence_untrusted_content(label, fc.content))

    return "\n".join(sections)

def _cap_context_requests(
    requests: list[ContextRequest],
    max_context_files: int,
) -> list[ContextRequest]:
    capped: list[ContextRequest] = []
    seen: set[str] = set()

    for req in requests:
        path = req.file_path.strip().lstrip("./")
        if not path or path in seen:
            continue
        seen.add(path)
        capped.append(ContextRequest(file_path=path, reason=req.reason.strip()))
        if len(capped) >= max_context_files:
            break

    return capped

def build_review_graph(
        *,
        agent_name: str, 
        planning_system_prompt: str,
        review_system_prompt: str,
        model: BaseChatModel,
        mcp_client: GitHubMCPClient,
        max_context_files: int = 3
):
    """Build a reusable, bounded 2-pass LangGraph workflow for a specialist agent."""
    logger = get_logger(agent_name)

    async def load_pr_context(state: ReviewState) -> dict[str, Any]:
        task = state["task_input"]
        metadata = task.metadata
        diff = task.diff

        if metadata is None:
            metadata = await mcp_client.get_pull_request(
                task.owner, task.repo, task.pr_number
            )
        if diff is None:
            diff = await mcp_client.get_pr_diff(
                task.owner, task.repo, task.pr_number
            )

        return {"metadata": metadata, "diff": diff, "extra_files": []}

    async def plan_context_requests(state: ReviewState) -> dict[str, Any]:
        metadata = _require_metadata(state)
        diff = _require_diff(state)
        has_reviewable = any(
            f.skipped_reason is None and f.line_numbered_patch for f in diff.files
        )
        if max_context_files <= 0 or not has_reviewable:
            return {"context_requests": []}

        messages = [
            SystemMessage(
                content=f"{planning_system_prompt}\n\n{UNTRUSTED_DATA_POLICY}"
            ),
            HumanMessage(
                content=_build_pr_context_prompt(metadata, diff)
            ),
        ]
        plan = await invoke_structured(model, messages, ContextPlan)
        capped = _cap_context_requests(plan.requests, max_context_files)
        log_event(
            logger,
            "context_plan_created",
            requested_count=len(plan.requests),
            capped_count=len(capped),
            paths=[r.file_path for r in capped],
        )
        return {"context_requests": capped}

    async def fetch_mcp_context(state: ReviewState) -> dict[str, Any]:
        task = state["task_input"]
        metadata = _require_metadata(state)
        fetched: list[FileContent] = []

        for req in state.get("context_requests", []):
            try:
                fc = await mcp_client.get_file_content(
                    task.owner,
                    task.repo,
                    req.file_path,
                    metadata.head_sha,
                )
                fetched.append(fc)
            except MCPClientError as exc:
                log_event(
                    logger,
                    "context_fetch_skipped",
                    path=req.file_path,
                    error=exc.message,
                )

        return {"extra_files": fetched}

    async def analyze(state: ReviewState) -> dict[str, Any]:
        metadata = _require_metadata(state)
        diff = _require_diff(state)
        extra_files = state.get("extra_files", [])
        messages = [
            SystemMessage(
                content=f"{review_system_prompt}\n\n{UNTRUSTED_DATA_POLICY}"
            ),
            HumanMessage(
                content=_build_pr_context_prompt(
                    metadata,
                    diff,
                    extra_files=extra_files,
                )
            ),
        ]
        raw_result = await invoke_structured(model, messages, RawAgentReviewResult)
        return {"raw_result": raw_result}

    async def verify(state: ReviewState) -> dict[str, Any]:
        raw_result = _require_raw_result(state)
        diff = _require_diff(state)
        extra_files = state.get("extra_files", [])
        verified, dropped = verify_findings(
            raw_result.findings,
            diff,
            extra_files=extra_files,
        )
        result = AgentReviewResult(
            agent=agent_name,
            summary=raw_result.summary,
            findings=verified,
            files_inspected=[fc.path for fc in extra_files],
            dropped_unverified_count=dropped,
        )
        log_event(
            logger,
            "findings_verified",
            kept=len(verified),
            dropped=dropped,
            files_inspected=len(extra_files),
        )
        return {"final_result": result}

    def _route_after_plan(state: ReviewState) -> str:
        return "fetch_mcp_context" if state.get("context_requests") else "analyze"

    graph = StateGraph(ReviewState)
    graph.add_node("load_pr_context", load_pr_context)
    graph.add_node("plan_context_requests", plan_context_requests)
    graph.add_node("fetch_mcp_context", fetch_mcp_context)
    graph.add_node("analyze", analyze)
    graph.add_node("verify", verify)

    graph.add_edge(START, "load_pr_context")
    graph.add_edge("load_pr_context", "plan_context_requests")
    graph.add_conditional_edges(
        "plan_context_requests",
        _route_after_plan,
        {"fetch_mcp_context": "fetch_mcp_context", "analyze": "analyze"},
    )
    graph.add_edge("fetch_mcp_context", "analyze")
    graph.add_edge("analyze", "verify")
    graph.add_edge("verify", END)

    return graph.compile()