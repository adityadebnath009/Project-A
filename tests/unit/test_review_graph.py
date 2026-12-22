from __future__ import annotations

import pytest

from pr_intelligence.schemas.pr import ChangedFile, FileContent, PRDiff, PRMetadata
from pr_intelligence.schemas.review import (
    ContextPlan,
    ContextRequest,
    RawAgentReviewResult,
    RawFinding,
    ReviewTaskInput,
    Severity,
)
from pr_intelligence.shared.mcp_client import MCPClientError
from pr_intelligence.shared.review_graph import build_review_graph


class _FakeStructured:
    def __init__(self, schema, responses):
        self._schema = schema
        self._responses = responses

    async def ainvoke(self, messages):
        return self._responses[self._schema]


class _FakeModel:
    def __init__(self, responses):
        self._responses = responses

    def with_structured_output(self, schema):
        return _FakeStructured(schema, self._responses)


class _FakeMCPClient:
    def __init__(self) -> None:
        self.fetched: list[tuple[str, str]] = []
        self.metadata_calls = 0
        self.diff_calls = 0

    async def get_pull_request(self, owner: str, repo: str, pr_number: int) -> PRMetadata:
        self.metadata_calls += 1
        return PRMetadata(
            owner=owner,
            repo=repo,
            pr_number=pr_number,
            title="Fix guard",
            state="open",
            author="alice",
            base_branch="main",
            head_branch="fix/guard",
            head_sha="sha123",
            html_url="https://github.com/acme/demo/pull/1",
            changed_files_count=1,
            additions=2,
            deletions=0,
        )

    async def get_pr_diff(self, owner: str, repo: str, pr_number: int) -> PRDiff:
        self.diff_calls += 1
        return PRDiff(
            owner=owner,
            repo=repo,
            pr_number=pr_number,
            files=[
                ChangedFile(
                    filename="auth.py",
                    status="modified",
                    line_numbered_patch="  10 | +if not user:\n  11 | +    return False",
                    changed_lines=[10, 11],
                )
            ],
        )

    async def get_file_content(
        self, owner: str, repo: str, path: str, ref: str
    ) -> FileContent:
        self.fetched.append((path, ref))
        if path == "missing.py":
            raise MCPClientError("404 not found")
        return FileContent(
            owner=owner,
            repo=repo,
            path=path,
            ref=ref,
            content="def helper(): pass",
            size_bytes=18,
        )


@pytest.mark.asyncio
async def test_review_graph_caps_fetches_tolerates_404_and_verifies() -> None:
    mcp = _FakeMCPClient()
    model = _FakeModel(
        {
            ContextPlan: ContextPlan(
                requests=[
                    ContextRequest(file_path="helper.py", reason="caller"),
                    ContextRequest(file_path="./helper.py", reason="duplicate"),
                    ContextRequest(file_path="missing.py", reason="gone"),
                    ContextRequest(file_path="a.py", reason="extra"),
                    ContextRequest(file_path="b.py", reason="over limit"),
                ]
            ),
            RawAgentReviewResult: RawAgentReviewResult(
                summary="One real finding and one hallucinated finding.",
                findings=[
                    RawFinding(
                        title="Real check",
                        severity=Severity.HIGH,
                        file="auth.py",
                        line=10,
                        category="logic",
                        evidence="if not user:",
                        recommendation="Verify empty object case.",
                    ),
                    RawFinding(
                        title="Hallucinated file",
                        severity=Severity.HIGH,
                        file="ghost.py",
                        line=1,
                        category="logic",
                        evidence="nope",
                        recommendation="Remove.",
                    ),
                ],
            ),
        }
    )

    graph = build_review_graph(
        agent_name="code-review-agent",
        planning_system_prompt="plan",
        review_system_prompt="review",
        model=model,
        mcp_client=mcp,
        max_context_files=3,
    )
    output = await graph.ainvoke(
        {"task_input": ReviewTaskInput(owner="acme", repo="demo", pr_number=1)}
    )
    result = output["final_result"]

    assert mcp.metadata_calls == 1
    assert mcp.diff_calls == 1
    assert mcp.fetched == [
        ("helper.py", "sha123"),
        ("missing.py", "sha123"),
        ("a.py", "sha123"),
    ]
    assert result.files_inspected == ["helper.py", "a.py"]
    assert len(result.findings) == 1
    assert result.findings[0].verified is True
    assert result.dropped_unverified_count == 1


@pytest.mark.asyncio
async def test_review_graph_reuses_prefetched_context_and_skips_fetch_when_empty() -> None:
    mcp = _FakeMCPClient()
    metadata = await mcp.get_pull_request("acme", "demo", 1)
    diff = await mcp.get_pr_diff("acme", "demo", 1)
    mcp.metadata_calls = 0
    mcp.diff_calls = 0

    model = _FakeModel(
        {
            ContextPlan: ContextPlan(requests=[]),
            RawAgentReviewResult: RawAgentReviewResult(summary="Looks clean.", findings=[]),
        }
    )

    graph = build_review_graph(
        agent_name="code-review-agent",
        planning_system_prompt="plan",
        review_system_prompt="review",
        model=model,
        mcp_client=mcp,
        max_context_files=3,
    )
    output = await graph.ainvoke(
        {
            "task_input": ReviewTaskInput(
                owner="acme",
                repo="demo",
                pr_number=1,
                metadata=metadata,
                diff=diff,
            )
        }
    )
    result = output["final_result"]

    assert mcp.metadata_calls == 0
    assert mcp.diff_calls == 0
    assert mcp.fetched == []
    assert result.summary == "Looks clean."
    assert result.findings == []
