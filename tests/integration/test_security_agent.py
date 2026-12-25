from __future__ import annotations

import uuid

import httpx
import pytest
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.types import Message, Part, Role, SendMessageRequest, TaskState

from pr_intelligence.agents.security.main import create_app
from pr_intelligence.config import Settings
from pr_intelligence.schemas.pr import ChangedFile, FileContent, PRDiff, PRMetadata
from pr_intelligence.schemas.review import (
    AgentReviewResult,
    ContextPlan,
    ContextRequest,
    RawAgentReviewResult,
    RawFinding,
    ReviewTaskInput,
    Severity,
)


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
    async def get_pull_request(self, owner: str, repo: str, pr_number: int) -> PRMetadata:
        return PRMetadata(
            owner=owner,
            repo=repo,
            pr_number=pr_number,
            title="Add user lookup endpoint",
            state="open",
            author="dev",
            base_branch="main",
            head_branch="feat/users",
            head_sha="sec123",
            html_url="https://github.com/acme/demo/pull/9",
            changed_files_count=1,
            additions=2,
            deletions=0,
        )

    async def get_pr_diff(self, owner: str, repo: str, pr_number: int) -> PRDiff:
        return PRDiff(
            owner=owner,
            repo=repo,
            pr_number=pr_number,
            files=[
                ChangedFile(
                    filename="users.py",
                    status="modified",
                    line_numbered_patch=(
                        '  12 | +API_KEY = "sk-live-secret-example"\n'
                        '  13 | +cursor.execute(f"SELECT * FROM users WHERE id={user_id}")'
                    ),
                    changed_lines=[12, 13],
                )
            ],
        )

    async def get_file_content(
        self, owner: str, repo: str, path: str, ref: str
    ) -> FileContent:
        return FileContent(
            owner=owner,
            repo=repo,
            path=path,
            ref=ref,
            content="def get_db(): return connect()",
            size_bytes=30,
        )


def _extract_task(event):
    task = event[0] if isinstance(event, tuple) else event
    return getattr(task, "task", task)


@pytest.mark.asyncio
async def test_security_agent_a2a_discovery_and_execution() -> None:
    settings = Settings(security_public_url="http://127.0.0.1:8002/")
    fake_model = _FakeModel(
        {
            ContextPlan: ContextPlan(
                requests=[ContextRequest(file_path="db.py", reason="verify query layer")]
            ),
            RawAgentReviewResult: RawAgentReviewResult(
                summary="Two security issues identified.",
                findings=[
                    RawFinding(
                        title="Hardcoded API secret",
                        severity=Severity.HIGH,
                        file="users.py",
                        line=12,
                        category="secrets",
                        evidence='API_KEY = "sk-live-secret-example"',
                        recommendation="Load secrets from environment variables.",
                    ),
                    RawFinding(
                        title="SQL injection vulnerability",
                        severity=Severity.CRITICAL,
                        file="users.py",
                        line=13,
                        category="injection",
                        evidence='cursor.execute(f"SELECT * FROM users WHERE id={user_id}")',
                        recommendation="Use parameterized SQL queries.",
                    ),
                ],
            ),
        }
    )

    app = create_app(settings=settings, model=fake_model, mcp_client=_FakeMCPClient())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1:8002",
    ) as hc:
        health = await hc.get("/health")
        assert health.status_code == 200
        assert health.json()["service"] == "security-agent"

        resolver = A2ACardResolver(httpx_client=hc, base_url="http://127.0.0.1:8002")
        card = await resolver.get_agent_card()
        assert card.name == "Security Agent"
        assert card.supported_interfaces[0].url == "http://127.0.0.1:8002/a2a"
        assert card.skills[0].id == "security-review"

        client = ClientFactory(
            ClientConfig(streaming=False, httpx_client=hc)
        ).create(card)

        task_input = ReviewTaskInput(
            owner="acme", repo="demo", pr_number=9, trace_id="trace-sec-1"
        )
        req = SendMessageRequest(
            message=Message(
                message_id=str(uuid.uuid4()),
                role=Role.ROLE_USER,
                parts=[Part(text=task_input.model_dump_json())],
            )
        )
        events = [ev async for ev in client.send_message(req)]
        task = _extract_task(events[-1])

        assert task.status.state == TaskState.TASK_STATE_COMPLETED
        assert task.artifacts[0].name == "security-review-report"
        result = AgentReviewResult.model_validate_json(task.artifacts[0].parts[0].text)
        assert result.agent == "security-agent"
        assert result.files_inspected == ["db.py"]
        assert len(result.findings) == 2
        assert all(f.verified is True for f in result.findings)
        assert result.dropped_unverified_count == 0

        bad_req = SendMessageRequest(
            message=Message(
                message_id=str(uuid.uuid4()),
                role=Role.ROLE_USER,
                parts=[Part(text="{bad json")],
            )
        )
        bad_events = [ev async for ev in client.send_message(bad_req)]
        bad_task = _extract_task(bad_events[-1])
        assert bad_task.status.state == TaskState.TASK_STATE_FAILED
