from __future__ import annotations

import httpx
import pytest

from pr_intelligence.agents.code_review.main import create_app as create_cr_app
from pr_intelligence.agents.security.main import create_app as create_sec_app
from pr_intelligence.config import Settings
from pr_intelligence.orchestrator.main import create_app as create_orch_app
from pr_intelligence.schemas.pr import ChangedFile, PRDiff, PRMetadata
from pr_intelligence.schemas.review import (
    ContextPlan,
    RawAgentReviewResult,
    RawFinding,
    Severity,
)
from pr_intelligence.shared.mcp_client import MCPClientError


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
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.metadata_calls = 0
        self.diff_calls = 0

    async def get_pull_request(self, owner: str, repo: str, pr_number: int) -> PRMetadata:
        self.metadata_calls += 1
        if self.fail:
            raise MCPClientError("GitHub rate limit exceeded")
        return PRMetadata(
            owner=owner,
            repo=repo,
            pr_number=pr_number,
            title="Update user query",
            state="open",
            author="alice",
            base_branch="main",
            head_branch="feat/query",
            head_sha="deadbeef1234",
            html_url=f"https://github.com/{owner}/{repo}/pull/{pr_number}",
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
                    filename="db.py",
                    status="modified",
                    line_numbered_patch=(
                        '  42 | +cursor.execute(f"SELECT * FROM users WHERE id={uid}")'
                    ),
                    changed_lines=[42],
                )
            ],
            skipped_files=["package-lock.json"],
        )


def _cr_model() -> _FakeModel:
    return _FakeModel(
        {
            ContextPlan: ContextPlan(requests=[]),
            RawAgentReviewResult: RawAgentReviewResult(
                summary="Unvalidated input.",
                findings=[
                    RawFinding(
                        title="Unvalidated input passed to SQL query",
                        severity=Severity.MEDIUM,
                        file="db.py",
                        line=42,
                        category="logic",
                        evidence='cursor.execute(f"SELECT * FROM users WHERE id={uid}")',
                        recommendation="Validate uid.",
                    )
                ],
            ),
        }
    )


def _sec_model() -> _FakeModel:
    return _FakeModel(
        {
            ContextPlan: ContextPlan(requests=[]),
            RawAgentReviewResult: RawAgentReviewResult(
                summary="Critical SQLi.",
                findings=[
                    RawFinding(
                        title="SQL injection vulnerability",
                        severity=Severity.CRITICAL,
                        file="db.py",
                        line=42,
                        category="injection",
                        evidence='cursor.execute(f"SELECT * FROM users WHERE id={uid}")',
                        recommendation="Use parameterized SQL queries.",
                    )
                ],
            ),
        }
    )


@pytest.mark.asyncio
async def test_orchestrator_api_full_flow_fetches_once_and_deduplicates() -> None:
    settings = Settings(
        code_review_public_url="http://127.0.0.1:8001",
        security_public_url="http://127.0.0.1:8002",
        specialist_agent_urls="http://127.0.0.1:8001,http://127.0.0.1:8002",
    )
    mcp = _FakeMCPClient()
    cr_app = create_cr_app(settings=settings, model=_cr_model())
    sec_app = create_sec_app(settings=settings, model=_sec_model())

    async with (
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=cr_app),
            base_url="http://127.0.0.1:8001",
        ) as cr_hc,
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=sec_app),
            base_url="http://127.0.0.1:8002",
        ) as sec_hc,
    ):
        orch_app = create_orch_app(
            settings=settings,
            mcp_client=mcp,
            httpx_clients={
                "http://127.0.0.1:8001": cr_hc,
                "http://127.0.0.1:8002": sec_hc,
            },
        )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=orch_app),
            base_url="http://127.0.0.1:8000",
        ) as orch_hc:
            health = await orch_hc.get("/health")
            assert health.status_code == 200
            assert health.json()["service"] == "orchestrator"

            resp = await orch_hc.post(
                "/review",
                json={"pr_url": "https://github.com/acme/demo/pull/42"},
            )

    assert resp.status_code == 200
    body = resp.json()
    assert mcp.metadata_calls == 1
    assert mcp.diff_calls == 1
    assert body["overall_status"] == "complete"
    # Overlapping SQLi finding merged from both specialists
    assert len(body["findings"]) == 1
    assert body["findings"][0]["severity"] == "critical"
    assert set(body["findings"][0]["sources"]) == {
        "code-review-agent",
        "security-agent",
    }
    assert body["trace"]["skipped_files"] == ["package-lock.json"]
    assert "PR Intelligence Report" in body["markdown_report"]


@pytest.mark.asyncio
async def test_orchestrator_api_partial_and_total_failure_modes() -> None:
    settings_partial = Settings(
        code_review_public_url="http://127.0.0.1:8001",
        specialist_agent_urls="http://127.0.0.1:8001,http://127.0.0.1:8999",
    )
    cr_app = create_cr_app(settings=settings_partial, model=_cr_model())
    mcp = _FakeMCPClient()

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=cr_app),
        base_url="http://127.0.0.1:8001",
    ) as cr_hc:
        orch_partial = create_orch_app(
            settings=settings_partial,
            mcp_client=mcp,
            httpx_clients={"http://127.0.0.1:8001": cr_hc},
        )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=orch_partial),
            base_url="http://127.0.0.1:8000",
        ) as orch_hc:
            r_partial = await orch_hc.post(
                "/review",
                json={"pr_url": "https://github.com/acme/demo/pull/42"},
            )
    assert r_partial.status_code == 200
    assert r_partial.json()["overall_status"] == "partial"
    assert len(r_partial.json()["findings"]) == 1

    settings_all_down = Settings(specialist_agent_urls="http://127.0.0.1:8998,http://127.0.0.1:8999")
    orch_down = create_orch_app(settings=settings_all_down, mcp_client=mcp)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=orch_down),
        base_url="http://127.0.0.1:8000",
    ) as orch_hc:
        r_down = await orch_hc.post(
            "/review",
            json={"pr_url": "https://github.com/acme/demo/pull/42"},
        )
    assert r_down.status_code == 200
    assert r_down.json()["overall_status"] == "failed"
    assert r_down.json()["findings"] == []


@pytest.mark.asyncio
async def test_orchestrator_api_error_status_codes() -> None:
    orch = create_orch_app(
        settings=Settings(),
        mcp_client=_FakeMCPClient(fail=True),
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=orch),
        base_url="http://127.0.0.1:8000",
    ) as orch_hc:
        r_400 = await orch_hc.post(
            "/review",
            json={"pr_url": "https://evil.com/not-github/1"},
        )
        r_502 = await orch_hc.post(
            "/review",
            json={"pr_url": "https://github.com/acme/demo/pull/42"},
        )

    assert r_400.status_code == 400
    assert r_502.status_code == 502
    assert "rate limit" in r_502.json()["detail"].lower()
