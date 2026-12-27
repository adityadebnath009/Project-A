from __future__ import annotations

import asyncio

import httpx
import pytest
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import (
    add_a2a_routes_to_fastapi,
    create_agent_card_routes,
    create_jsonrpc_routes,
)
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
from a2a.types import Part, Task, TaskState, TaskStatus
from fastapi import FastAPI

from pr_intelligence.agents.code_review.agent_card import (
    build_agent_card as build_cr_card,
)
from pr_intelligence.agents.code_review.main import create_app as create_cr_app
from pr_intelligence.agents.security.main import create_app as create_sec_app
from pr_intelligence.config import Settings
from pr_intelligence.orchestrator.client import delegate_reviews
from pr_intelligence.orchestrator.discovery import discover_agents
from pr_intelligence.schemas.pr import ChangedFile, PRDiff, PRMetadata
from pr_intelligence.schemas.report import AgentStatus
from pr_intelligence.schemas.review import (
    ContextPlan,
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
        value = self._responses[self._schema]
        if isinstance(value, Exception):
            raise value
        return value


class _FakeModel:
    def __init__(self, responses):
        self._responses = responses

    def with_structured_output(self, schema):
        return _FakeStructured(schema, self._responses)


class _SlowModel:
    async def ainvoke(self, messages):
        await asyncio.sleep(0.5)
        return ContextPlan(requests=[])

    def with_structured_output(self, schema):
        return self


class _InvalidArtifactExecutor(AgentExecutor):
    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        assert context.task_id and context.context_id
        if context.current_task is None:
            await event_queue.enqueue_event(
                Task(
                    id=context.task_id,
                    context_id=context.context_id,
                    status=TaskStatus(state=TaskState.TASK_STATE_SUBMITTED),
                )
            )
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)
        await updater.start_work()
        await updater.add_artifact(
            parts=[Part(text="not valid AgentReviewResult json")],
            name="bad-report",
        )
        await updater.complete()

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        return None


def _sample_task_input() -> ReviewTaskInput:
    metadata = PRMetadata(
        owner="acme",
        repo="demo",
        pr_number=5,
        title="Update app",
        state="open",
        author="alice",
        base_branch="main",
        head_branch="feat/x",
        head_sha="sha123",
        html_url="https://github.com/acme/demo/pull/5",
        changed_files_count=1,
        additions=2,
        deletions=0,
    )
    diff = PRDiff(
        owner="acme",
        repo="demo",
        pr_number=5,
        files=[
            ChangedFile(
                filename="app.py",
                status="modified",
                line_numbered_patch=(
                    "  10 | +for i in range(len(x) + 1):\n"
                    '  11 | +    db.execute(f"SELECT * FROM u WHERE id={uid}")'
                ),
                changed_lines=[10, 11],
            )
        ],
    )
    return ReviewTaskInput(
        owner="acme",
        repo="demo",
        pr_number=5,
        trace_id="trace-orch-test",
        metadata=metadata,
        diff=diff,
    )


def _cr_ok_model() -> _FakeModel:
    return _FakeModel(
        {
            ContextPlan: ContextPlan(requests=[]),
            RawAgentReviewResult: RawAgentReviewResult(
                summary="Found off-by-one bug.",
                findings=[
                    RawFinding(
                        title="Off-by-one loop bound",
                        severity=Severity.MEDIUM,
                        file="app.py",
                        line=10,
                        category="logic",
                        evidence="range(len(x) + 1)",
                        recommendation="Use range(len(x)).",
                    )
                ],
            ),
        }
    )


def _sec_ok_model() -> _FakeModel:
    return _FakeModel(
        {
            ContextPlan: ContextPlan(requests=[]),
            RawAgentReviewResult: RawAgentReviewResult(
                summary="Found SQL injection.",
                findings=[
                    RawFinding(
                        title="SQL injection",
                        severity=Severity.CRITICAL,
                        file="app.py",
                        line=11,
                        category="injection",
                        evidence='f"SELECT * FROM u WHERE id={uid}"',
                        recommendation="Use parameterized query.",
                    )
                ],
            ),
        }
    )


def _build_bad_artifact_app(base_url: str) -> FastAPI:
    card = build_cr_card(base_url)
    handler = DefaultRequestHandler(
        agent_executor=_InvalidArtifactExecutor(),
        task_store=InMemoryTaskStore(),
        agent_card=card,
    )
    app = FastAPI()
    add_a2a_routes_to_fastapi(
        app,
        agent_card_routes=create_agent_card_routes(card),
        jsonrpc_routes=create_jsonrpc_routes(handler, rpc_url="/a2a"),
    )
    return app


@pytest.mark.asyncio
async def test_discovery_handles_offline_and_timeout_gracefully() -> None:
    settings = Settings(code_review_public_url="http://127.0.0.1:8001")
    cr_app = create_cr_app(settings=settings, model=_cr_ok_model())

    slow_app = FastAPI()

    @slow_app.get("/.well-known/agent-card.json")
    async def slow_card():
        await asyncio.sleep(0.5)
        return {}

    async with (
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=cr_app),
            base_url="http://127.0.0.1:8001",
        ) as cr_hc,
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=slow_app),
            base_url="http://127.0.0.1:8004",
        ) as slow_hc,
    ):
        discovered, unavailable = await discover_agents(
            [
                "http://127.0.0.1:8001",
                "http://127.0.0.1:8004",
                "http://127.0.0.1:8999",
            ],
            timeout_seconds=0.1,
            httpx_clients={
                "http://127.0.0.1:8001": cr_hc,
                "http://127.0.0.1:8004": slow_hc,
            },
        )

    assert len(discovered) == 1
    assert discovered[0].card.name == "Code Review Agent"
    by_url = {r.base_url: r for r in unavailable}
    assert by_url["http://127.0.0.1:8004"].status == AgentStatus.TIMED_OUT
    assert by_url["http://127.0.0.1:8999"].status == AgentStatus.UNAVAILABLE


@pytest.mark.asyncio
async def test_delegation_handles_crash_timeout_and_invalid_artifact_without_losing_healthy_agent() -> None:
    settings = Settings(
        code_review_public_url="http://127.0.0.1:8001",
        security_public_url="http://127.0.0.1:8002",
    )
    cr_app = create_cr_app(settings=settings, model=_cr_ok_model())
    crash_model = _FakeModel(
        {
            ContextPlan: ContextPlan(requests=[]),
            RawAgentReviewResult: RuntimeError("LLM provider exploded"),
        }
    )
    sec_crash_app = create_sec_app(settings=settings, model=crash_model)
    sec_slow_app = create_sec_app(
        settings=Settings(security_public_url="http://127.0.0.1:8005"),
        model=_SlowModel(),
    )
    bad_app = _build_bad_artifact_app("http://127.0.0.1:8006")

    async with (
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=cr_app),
            base_url="http://127.0.0.1:8001",
        ) as cr_hc,
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=sec_crash_app),
            base_url="http://127.0.0.1:8002",
        ) as sec_crash_hc,
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=sec_slow_app),
            base_url="http://127.0.0.1:8005",
        ) as sec_slow_hc,
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=bad_app),
            base_url="http://127.0.0.1:8006",
        ) as bad_hc,
    ):
        clients = {
            "http://127.0.0.1:8001": cr_hc,
            "http://127.0.0.1:8002": sec_crash_hc,
            "http://127.0.0.1:8005": sec_slow_hc,
            "http://127.0.0.1:8006": bad_hc,
        }
        discovered, unavailable = await discover_agents(
            list(clients.keys()),
            timeout_seconds=2.0,
            httpx_clients=clients,
        )
        assert len(discovered) == 4
        assert unavailable == []

        records, reviews, _ = await delegate_reviews(
            discovered,
            _sample_task_input(),
            timeout_seconds=0.15,
            httpx_clients=clients,
        )

    assert len(reviews) == 1
    assert reviews[0].agent == "code-review-agent"

    by_url = {r.base_url: r for r in records}
    assert by_url["http://127.0.0.1:8001"].status == AgentStatus.COMPLETED
    assert by_url["http://127.0.0.1:8002"].status == AgentStatus.FAILED
    assert "LLM provider exploded" in (by_url["http://127.0.0.1:8002"].error or "")
    assert by_url["http://127.0.0.1:8005"].status == AgentStatus.TIMED_OUT
    assert by_url["http://127.0.0.1:8006"].status == AgentStatus.FAILED
    assert "Invalid AgentReviewResult artifact" in (
        by_url["http://127.0.0.1:8006"].error or ""
    )


@pytest.mark.asyncio
async def test_full_concurrent_happy_path_both_specialists() -> None:
    settings = Settings(
        code_review_public_url="http://127.0.0.1:8001",
        security_public_url="http://127.0.0.1:8002",
    )
    cr_app = create_cr_app(settings=settings, model=_cr_ok_model())
    sec_app = create_sec_app(settings=settings, model=_sec_ok_model())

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
        clients = {
            "http://127.0.0.1:8001": cr_hc,
            "http://127.0.0.1:8002": sec_hc,
        }
        discovered, unavailable = await discover_agents(
            list(clients.keys()),
            timeout_seconds=2.0,
            httpx_clients=clients,
        )
        assert len(discovered) == 2 and unavailable == []

        records, reviews, _ = await delegate_reviews(
            discovered,
            _sample_task_input(),
            timeout_seconds=5.0,
            httpx_clients=clients,
        )

    assert len(records) == 2
    assert all(r.status == AgentStatus.COMPLETED for r in records)
    assert {r.agent for r in reviews} == {"code-review-agent", "security-agent"}
