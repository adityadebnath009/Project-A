from __future__ import annotations

import uuid

import httpx
import pytest
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.types import Message, Part, Role, SendMessageRequest, TaskState

from pr_intelligence.agents.code_review.main import create_app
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
            title="Fix division helper",
            state="open",
            author="dev",
            base_branch="main",
            head_branch="fix/div",
            head_sha="abc123",
            html_url="https://github.com/acme/demo/pull/1",
            changed_files_count=1,
            additions=1,
            deletions=0,
        )

    async def get_pr_diff(self, owner: str, repo: str, pr_number: int) -> PRDiff:
        return PRDiff(
            owner=owner,
            repo=repo,
            pr_number=pr_number,
            files=[
                ChangedFile(
                    filename="calc.py",
                    status="modified",
                    line_numbered_patch="  10 | +return a / b",
                    changed_lines=[10],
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
            content="def div(a, b):\n    return a / b",
            size_bytes=30,
        )


def _extract_task(event):
    task = event[0] if isinstance(event, tuple) else event
    return getattr(task, "task", task)


@pytest.mark.asyncio
async def test_code_review_agent_a2a_discovery_and_execution() -> None:
    settings = Settings(code_review_public_url="http://127.0.0.1:8001")
    fake_model = _FakeModel(
        {
            ContextPlan: ContextPlan(
                requests=[ContextRequest(file_path="calc.py", reason="check callers")]
            ),
            RawAgentReviewResult: RawAgentReviewResult(
                summary="Division by zero risk found.",
                findings=[
                    RawFinding(
                        title="Unchecked division by zero",
                        severity=Severity.HIGH,
                        file="calc.py",
                        line=10,
                        category="edge_case",
                        evidence="return a / b",
                        recommendation="Guard against b == 0.",
                    )
                ],
            ),
        }
    )

    app = create_app(settings=settings, model=fake_model, mcp_client=_FakeMCPClient())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1:8001",
    ) as hc:
        health = await hc.get("/health")
        assert health.status_code == 200
        assert health.json()["service"] == "code-review-agent"

        resolver = A2ACardResolver(httpx_client=hc, base_url="http://127.0.0.1:8001")
        card = await resolver.get_agent_card()
        assert card.name == "Code Review Agent"
        assert card.supported_interfaces[0].url == "http://127.0.0.1:8001/a2a"
        assert card.skills[0].id == "code-review"

        client = ClientFactory(
            ClientConfig(streaming=False, httpx_client=hc)
        ).create(card)

        task_input = ReviewTaskInput(
            owner="acme", repo="demo", pr_number=1, trace_id="trace-123"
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
        result = AgentReviewResult.model_validate_json(task.artifacts[0].parts[0].text)
        assert result.agent == "code-review-agent"
        assert result.files_inspected == ["calc.py"]
        assert len(result.findings) == 1
        assert result.findings[0].verified is True

        bad_req = SendMessageRequest(
            message=Message(
                message_id=str(uuid.uuid4()),
                role=Role.ROLE_USER,
                parts=[Part(text="not valid json")],
            )
        )
        bad_events = [ev async for ev in client.send_message(bad_req)]
        bad_task = _extract_task(bad_events[-1])
        assert bad_task.status.state == TaskState.TASK_STATE_FAILED
