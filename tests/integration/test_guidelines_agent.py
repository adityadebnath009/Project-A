from __future__ import annotations

import httpx
import pytest

from pr_intelligence.agents.guidelines.main import create_app as create_guidelines_app
from pr_intelligence.config import Settings
from pr_intelligence.orchestrator.client import delegate_reviews
from pr_intelligence.orchestrator.discovery import discover_agents
from pr_intelligence.schemas.pr import (
    ChangedFile,
    FileContent,
    PRDiff,
    PRMetadata,
    RepoTree,
)
from pr_intelligence.schemas.report import AgentStatus
from pr_intelligence.shared.mcp_client import MCPClientError, _format_exception
from pr_intelligence.schemas.review import (
    GuidelineStatus,
    RawGuidelineCheck,
    RawGuidelinesEvaluation,
    ReviewTaskInput,
)


class _FakeStructured:
    def __init__(self, schema, response):
        self._schema = schema
        self._response = response

    async def ainvoke(self, messages):
        return self._response


class _CountingModel:
    def __init__(self, response: RawGuidelinesEvaluation) -> None:
        self._response = response
        self.calls = 0

    def with_structured_output(self, schema):
        self.calls += 1
        return _FakeStructured(schema, self._response)


class _FakeMCPClient:
    def __init__(self, paths: list[str], content: str = "") -> None:
        self.paths = paths
        self.content = content
        self.tree_refs: list[str] = []
        self.file_refs: list[str] = []

    async def get_repository_tree(self, owner: str, repo: str, ref: str) -> RepoTree:
        self.tree_refs.append(ref)
        return RepoTree(owner=owner, repo=repo, ref=ref, paths=self.paths)

    async def get_file_content(
        self, owner: str, repo: str, path: str, ref: str
    ) -> FileContent:
        self.file_refs.append(ref)
        return FileContent(
            owner=owner,
            repo=repo,
            path=path,
            ref=ref,
            content=self.content,
            size_bytes=len(self.content),
        )


def _sample_task() -> ReviewTaskInput:
    metadata = PRMetadata(
        owner="pallets",
        repo="flask",
        pr_number=5660,
        title="Move parts of session code to sansio",
        body="Refactor session helpers.",
        state="open",
        author="dev",
        base_branch="main",
        head_branch="session",
        head_sha="028160e4head",
        html_url="https://github.com/pallets/flask/pull/5660",
        changed_files_count=2,
        additions=20,
        deletions=10,
    )
    diff = PRDiff(
        owner="pallets",
        repo="flask",
        pr_number=5660,
        files=[
            ChangedFile(
                filename="src/flask/sessions.py",
                status="modified",
                line_numbered_patch="  10 | +pass",
                changed_lines=[10],
            ),
            ChangedFile(
                filename="src/flask/sansio/sessions.py",
                status="added",
                line_numbered_patch="   1 | +pass",
                changed_lines=[1],
            ),
        ],
    )
    return ReviewTaskInput(
        owner="pallets",
        repo="flask",
        pr_number=5660,
        trace_id="trace-guide-test",
        metadata=metadata,
        diff=diff,
    )


@pytest.mark.asyncio
async def test_guidelines_agent_uses_base_branch_and_verifies_quotes() -> None:
    doc = (
        "Ensure each step is complete:\n"
        "- Add tests that demonstrate the correct behavior of the change.\n"
        "- Add an entry in CHANGES.rst summarizing the change.\n"
        "- All CI tests must pass before review.\n"
    )
    mcp = _FakeMCPClient(paths=["README.md", "CONTRIBUTING.rst"], content=doc)
    model = _CountingModel(
        RawGuidelinesEvaluation(
            summary="Checked PR against CONTRIBUTING.rst.",
            checks=[
                RawGuidelineCheck(
                    rule="Add tests",
                    status=GuidelineStatus.FAIL,
                    guideline_quote="Add tests that demonstrate the correct behavior of the change.",
                    evidence="Changed files: src/flask/sessions.py, src/flask/sansio/sessions.py",
                    note="No test files were modified.",
                ),
                RawGuidelineCheck(
                    rule="CI passes",
                    status=GuidelineStatus.UNKNOWN,
                    guideline_quote="All CI tests must pass before review.",
                    evidence="CI status is not available.",
                    note="Cannot verify without CI.",
                ),
                RawGuidelineCheck(
                    rule="Hallucinated rule",
                    status=GuidelineStatus.FAIL,
                    guideline_quote="Sign commits with a hardware GPG key.",
                    evidence="No signature visible.",
                    note="Should be dropped by verifier.",
                ),
            ],
        )
    )
    settings = Settings(guidelines_public_url="http://127.0.0.1:8004")
    app = create_guidelines_app(settings=settings, model=model, mcp_client=mcp)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1:8004",
    ) as hc:
        clients = {"http://127.0.0.1:8004": hc}
        discovered, unavailable = await discover_agents(
            ["http://127.0.0.1:8004"],
            timeout_seconds=2.0,
            httpx_clients=clients,
        )
        assert len(discovered) == 1 and unavailable == []
        assert "guidelines-check" in discovered[0].skills

        records, reviews, guidelines = await delegate_reviews(
            discovered,
            _sample_task(),
            timeout_seconds=5.0,
            httpx_clients=clients,
        )

    assert reviews == []
    assert len(records) == 1
    assert records[0].status == AgentStatus.COMPLETED
    assert records[0].findings_count == 1  # 1 verified FAIL check
    assert records[0].dropped_unverified_count == 1
    assert guidelines is not None
    assert guidelines.found is True
    assert guidelines.file_path == "CONTRIBUTING.rst"
    assert guidelines.ref_used == "main"
    assert len(guidelines.checks) == 2
    assert guidelines.dropped_unverified_count == 1
    # Security assertion: ALWAYS fetched from base_branch, NEVER head_sha!
    assert mcp.tree_refs == ["main"]
    assert mcp.file_refs == ["main"]


@pytest.mark.asyncio
async def test_guidelines_agent_skips_llm_when_no_guide_found() -> None:
    mcp = _FakeMCPClient(paths=["README.md", "src/app.py"])
    model = _CountingModel(RawGuidelinesEvaluation(summary="unused", checks=[]))
    settings = Settings(guidelines_public_url="http://127.0.0.1:8004")
    app = create_guidelines_app(settings=settings, model=model, mcp_client=mcp)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1:8004",
    ) as hc:
        clients = {"http://127.0.0.1:8004": hc}
        discovered, _ = await discover_agents(
            ["http://127.0.0.1:8004"],
            timeout_seconds=2.0,
            httpx_clients=clients,
        )
        records, reviews, guidelines = await delegate_reviews(
            discovered,
            _sample_task(),
            timeout_seconds=5.0,
            httpx_clients=clients,
        )

    assert reviews == []
    assert records[0].status == AgentStatus.COMPLETED
    assert guidelines is not None
    assert guidelines.found is False
    assert guidelines.checks == []
    assert model.calls == 0


@pytest.mark.asyncio
async def test_guidelines_agent_falls_back_to_direct_probe_when_tree_fails() -> None:
    class _FailingTreeMCPClient:
        def __init__(self) -> None:
            self.probed_paths: list[str] = []
            self.file_refs: list[str] = []

        async def get_repository_tree(self, owner: str, repo: str, ref: str) -> RepoTree:
            raise MCPClientError("SSE event exceeded buffer limit")

        async def get_file_content(
            self, owner: str, repo: str, path: str, ref: str
        ) -> FileContent:
            self.probed_paths.append(path)
            self.file_refs.append(ref)
            if path == "CONTRIBUTING.md":
                content = "Please add unit tests for every behavior change."
                return FileContent(
                    owner=owner,
                    repo=repo,
                    path=path,
                    ref=ref,
                    content=content,
                    size_bytes=len(content),
                )
            raise MCPClientError("Resource not found")

    mcp = _FailingTreeMCPClient()
    model = _CountingModel(
        RawGuidelinesEvaluation(
            summary="Checked via fallback probe.",
            checks=[
                RawGuidelineCheck(
                    rule="Add unit tests",
                    status=GuidelineStatus.FAIL,
                    guideline_quote="Please add unit tests for every behavior change.",
                    evidence="No test files changed.",
                    note="Missing unit tests.",
                )
            ],
        )
    )
    settings = Settings(guidelines_public_url="http://127.0.0.1:8004")
    app = create_guidelines_app(settings=settings, model=model, mcp_client=mcp)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1:8004",
    ) as hc:
        clients = {"http://127.0.0.1:8004": hc}
        discovered, _ = await discover_agents(
            ["http://127.0.0.1:8004"],
            timeout_seconds=2.0,
            httpx_clients=clients,
        )
        records, _, guidelines = await delegate_reviews(
            discovered,
            _sample_task(),
            timeout_seconds=5.0,
            httpx_clients=clients,
        )

    assert records[0].status == AgentStatus.COMPLETED
    assert guidelines is not None
    assert guidelines.found is True
    assert guidelines.file_path == "CONTRIBUTING.md"
    assert guidelines.ref_used == "main"
    assert len(guidelines.checks) == 1
    assert mcp.file_refs == ["main"]


def test_format_exception_unwraps_nested_exception_group() -> None:
    inner = ValueError("SSE event exceeded 1048576 bytes")
    wrapped = ExceptionGroup("unhandled errors in a TaskGroup", [inner])
    assert _format_exception(wrapped) == "SSE event exceeded 1048576 bytes"
