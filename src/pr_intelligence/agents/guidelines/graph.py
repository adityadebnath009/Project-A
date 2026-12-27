from __future__ import annotations

from typing import Any, NotRequired, TypedDict

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from pr_intelligence.agents.guidelines.prompts import GUIDELINES_SYSTEM_PROMPT
from pr_intelligence.agents.guidelines.verifier import verify_guideline_checks
from pr_intelligence.config import Settings, get_settings
from pr_intelligence.logging import get_logger, log_event
from pr_intelligence.schemas.pr import FileContent, PRDiff, PRMetadata
from pr_intelligence.schemas.review import (
    GuidelinesResult,
    RawGuidelinesEvaluation,
    ReviewTaskInput,
)
from pr_intelligence.shared.llm import build_chat_model, invoke_structured
from pr_intelligence.shared.mcp_client import GitHubMCPClient, MCPClientError
from pr_intelligence.shared.safety import UNTRUSTED_DATA_POLICY, fence_untrusted_content

_CONTRIBUTING_PRIORITY = (
    "CONTRIBUTING.md",
    "CONTRIBUTING.rst",
    "CONTRIBUTING.txt",
    "CONTRIBUTING",
    ".github/CONTRIBUTING.md",
    ".github/CONTRIBUTING.rst",
    "docs/CONTRIBUTING.md",
    "docs/CONTRIBUTING.rst",
)
_FALLBACK_FILENAMES = frozenset(
    {"contributing.md", "contributing.rst", "contributing.txt", "contributing"}
)


class GuidelinesState(TypedDict):
    task_input: ReviewTaskInput
    metadata: NotRequired[PRMetadata]
    diff: NotRequired[PRDiff]
    doc_file: NotRequired[FileContent]
    raw_eval: NotRequired[RawGuidelinesEvaluation]
    final_result: NotRequired[GuidelinesResult]


def select_contributing_path(paths: list[str]) -> str | None:
    """Pick the most authoritative contributing guide path from a repo tree."""
    path_set = set(paths)
    for candidate in _CONTRIBUTING_PRIORITY:
        if candidate in path_set:
            return candidate

    matches = [
        p for p in paths if p.rsplit("/", 1)[-1].lower() in _FALLBACK_FILENAMES
    ]
    if not matches:
        return None
    matches.sort(key=lambda p: (p.count("/"), len(p), p))
    return matches[0]


def _require_metadata(state: GuidelinesState) -> PRMetadata:
    metadata = state.get("metadata")
    if metadata is None:
        raise RuntimeError("GuidelinesState missing 'metadata'")
    return metadata


def _require_diff(state: GuidelinesState) -> PRDiff:
    diff = state.get("diff")
    if diff is None:
        raise RuntimeError("GuidelinesState missing 'diff'")
    return diff


def _require_doc_file(state: GuidelinesState) -> FileContent:
    doc_file = state.get("doc_file")
    if doc_file is None:
        raise RuntimeError("GuidelinesState missing 'doc_file'")
    return doc_file


def _require_raw_eval(state: GuidelinesState) -> RawGuidelinesEvaluation:
    raw_eval = state.get("raw_eval")
    if raw_eval is None:
        raise RuntimeError("GuidelinesState missing 'raw_eval'")
    return raw_eval


def _build_guidelines_prompt(
    metadata: PRMetadata,
    diff: PRDiff,
    doc_file: FileContent,
) -> str:
    changed_paths = [f.filename for f in diff.files]
    changed_summary = "\n".join(f"- {p}" for p in changed_paths) or "(none)"

    sections: list[str] = [
        f"Repository: {metadata.owner}/{metadata.repo}",
        f"PR Number: {metadata.pr_number}",
        f"Branches: {metadata.head_branch} -> {metadata.base_branch}",
        f"Changed files count: {metadata.changed_files_count}",
        f"Diff truncated: {diff.truncated}",
        "",
        f"Contributing Guide ({doc_file.path} @ {doc_file.ref}):",
        fence_untrusted_content(f"contributing:{doc_file.path}", doc_file.content),
        "",
        "Pull Request Title:",
        fence_untrusted_content("pr_title", metadata.title),
        "",
        "Pull Request Description:",
        fence_untrusted_content("pr_description", metadata.body or "(empty)"),
        "",
        "All Changed File Paths:",
        fence_untrusted_content("changed_files", changed_summary),
        "",
        "Changed File Diffs:",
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

    return "\n".join(sections)


def build_guidelines_graph(
    *,
    settings: Settings | None = None,
    model: BaseChatModel | None = None,
    mcp_client: GitHubMCPClient | None = None,
):
    resolved_settings = settings or get_settings()
    resolved_model = model or build_chat_model(resolved_settings)
    resolved_mcp = mcp_client or GitHubMCPClient(resolved_settings.mcp_server_url)
    logger = get_logger("guidelines-agent")

    async def load_pr_context(state: GuidelinesState) -> dict[str, Any]:
        task = state["task_input"]
        metadata = task.metadata
        diff = task.diff

        if metadata is None:
            metadata = await resolved_mcp.get_pull_request(
                task.owner, task.repo, task.pr_number
            )
        if diff is None:
            diff = await resolved_mcp.get_pr_diff(
                task.owner, task.repo, task.pr_number
            )

        return {"metadata": metadata, "diff": diff}

    async def _probe_priority_guides(
        owner: str, repo: str, base_ref: str
    ) -> FileContent | None:
        for candidate in _CONTRIBUTING_PRIORITY:
            try:
                return await resolved_mcp.get_file_content(
                    owner, repo, candidate, base_ref
                )
            except MCPClientError:
                continue
        return None

    async def find_and_fetch_guidelines(state: GuidelinesState) -> dict[str, Any]:
        task = state["task_input"]
        metadata = _require_metadata(state)
        base_ref = metadata.base_branch  # Always base branch, never head_sha.

        tree_error: str | None = None
        tree_truncated = False
        guide_path: str | None = None

        try:
            tree = await resolved_mcp.get_repository_tree(
                task.owner, task.repo, base_ref
            )
            tree_truncated = tree.truncated
            guide_path = select_contributing_path(tree.paths)
        except MCPClientError as exc:
            tree_error = exc.message
            log_event(
                logger,
                "guidelines_tree_failed",
                ref=base_ref,
                error=exc.message,
            )

        if guide_path is None:
            if tree_error is not None or tree_truncated:
                probed = await _probe_priority_guides(
                    task.owner, task.repo, base_ref
                )
                if probed is not None:
                    log_event(
                        logger,
                        "guidelines_found_via_probe",
                        path=probed.path,
                        ref=base_ref,
                    )
                    return {"doc_file": probed}

            if tree_error is not None:
                return {
                    "final_result": GuidelinesResult(
                        found=False,
                        ref_used=base_ref,
                        summary=f"Could not inspect repository tree on '{base_ref}': {tree_error}",
                    )
                }

            log_event(logger, "guidelines_not_found", ref=base_ref)
            return {
                "final_result": GuidelinesResult(
                    found=False,
                    ref_used=base_ref,
                    summary=f"No CONTRIBUTING guide found on base branch '{base_ref}'.",
                )
            }

        try:
            doc_file = await resolved_mcp.get_file_content(
                task.owner, task.repo, guide_path, base_ref
            )
        except MCPClientError as exc:
            log_event(
                logger,
                "guidelines_fetch_failed",
                path=guide_path,
                ref=base_ref,
                error=exc.message,
            )
            return {
                "final_result": GuidelinesResult(
                    found=False,
                    file_path=guide_path,
                    ref_used=base_ref,
                    summary=f"Found '{guide_path}' on '{base_ref}', but failed to fetch it: {exc.message}",
                )
            }

        return {"doc_file": doc_file}

    async def evaluate_guidelines(state: GuidelinesState) -> dict[str, Any]:
        metadata = _require_metadata(state)
        diff = _require_diff(state)
        doc_file = _require_doc_file(state)
        messages = [
            SystemMessage(
                content=f"{GUIDELINES_SYSTEM_PROMPT}\n\n{UNTRUSTED_DATA_POLICY}"
            ),
            HumanMessage(content=_build_guidelines_prompt(metadata, diff, doc_file)),
        ]
        raw_eval = await invoke_structured(
            resolved_model, messages, RawGuidelinesEvaluation
        )
        return {"raw_eval": raw_eval}

    async def verify_guidelines(state: GuidelinesState) -> dict[str, Any]:
        metadata = _require_metadata(state)
        doc_file = _require_doc_file(state)
        raw_eval = _require_raw_eval(state)
        verified, dropped = verify_guideline_checks(
            raw_eval.checks, doc_file.content
        )
        log_event(
            logger,
            "guidelines_verified",
            path=doc_file.path,
            kept=len(verified),
            dropped=dropped,
        )
        return {
            "final_result": GuidelinesResult(
                found=True,
                file_path=doc_file.path,
                ref_used=metadata.base_branch,
                summary=raw_eval.summary,
                checks=verified,
                dropped_unverified_count=dropped,
            )
        }

    def _route_after_fetch(state: GuidelinesState) -> str:
        return "evaluate_guidelines" if state.get("doc_file") is not None else END

    graph = StateGraph(GuidelinesState)
    graph.add_node("load_pr_context", load_pr_context)
    graph.add_node("find_and_fetch_guidelines", find_and_fetch_guidelines)
    graph.add_node("evaluate_guidelines", evaluate_guidelines)
    graph.add_node("verify_guidelines", verify_guidelines)

    graph.add_edge(START, "load_pr_context")
    graph.add_edge("load_pr_context", "find_and_fetch_guidelines")
    graph.add_conditional_edges(
        "find_and_fetch_guidelines",
        _route_after_fetch,
        {"evaluate_guidelines": "evaluate_guidelines", END: END},
    )
    graph.add_edge("evaluate_guidelines", "verify_guidelines")
    graph.add_edge("verify_guidelines", END)

    return graph.compile()