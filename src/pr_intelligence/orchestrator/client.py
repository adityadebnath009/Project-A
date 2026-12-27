from __future__ import annotations

import asyncio
import time
import uuid

import httpx
from a2a.client import ClientConfig, ClientFactory
from a2a.types import Message, Part, Role, SendMessageRequest, TaskState
from pydantic import ValidationError

from pr_intelligence.logging import get_logger, log_event
from pr_intelligence.orchestrator.discovery import DiscoveredAgent
from pr_intelligence.schemas.report import AgentExecutionRecord, AgentStatus
from pr_intelligence.schemas.review import (
    AgentReviewResult,
    GuidelinesResult,
    GuidelineStatus,
    ReviewTaskInput,
)


def _extract_task(event):
    obj = event[0] if isinstance(event, tuple) else event
    return getattr(obj, "task", obj)


def _extract_status_error(task) -> str:
    msg = getattr(getattr(task, "status", None), "message", None)
    if msg and getattr(msg, "parts", None):
        texts = [p.text for p in msg.parts if getattr(p, "text", "")]
        if texts:
            return "\n".join(texts)
    return "Specialist agent task failed."


async def _invoke_one(
    agent: DiscoveredAgent,
    task_input: ReviewTaskInput,
    timeout_seconds: float,
    httpx_client: httpx.AsyncClient | None = None,
) -> tuple[AgentExecutionRecord, AgentReviewResult | GuidelinesResult | None]:
    start = time.perf_counter()
    is_guidelines = "guidelines-check" in agent.skills
    expected_schema = "GuidelinesResult" if is_guidelines else "AgentReviewResult"

    async def _call() -> AgentReviewResult | GuidelinesResult:
        req = SendMessageRequest(
            message=Message(
                message_id=str(uuid.uuid4()),
                role=Role.ROLE_USER,
                parts=[Part(text=task_input.model_dump_json())],
            )
        )
        if httpx_client is not None:
            client = ClientFactory(
                ClientConfig(streaming=False, httpx_client=httpx_client)
            ).create(agent.card)
            events = [ev async for ev in client.send_message(req)]
        else:
            async with httpx.AsyncClient(timeout=timeout_seconds) as hc:
                client = ClientFactory(
                    ClientConfig(streaming=False, httpx_client=hc)
                ).create(agent.card)
                events = [ev async for ev in client.send_message(req)]

        if not events:
            raise ValueError("Agent returned no A2A task events.")

        task = _extract_task(events[-1])
        if task.status.state != TaskState.TASK_STATE_COMPLETED:
            raise RuntimeError(_extract_status_error(task))

        if not task.artifacts or not task.artifacts[0].parts:
            raise ValueError("Agent completed without returning an artifact.")

        artifact_text = task.artifacts[0].parts[0].text
        if is_guidelines:
            return GuidelinesResult.model_validate_json(artifact_text)
        return AgentReviewResult.model_validate_json(artifact_text)

    try:
        result = await asyncio.wait_for(_call(), timeout=timeout_seconds)
        latency_ms = round((time.perf_counter() - start) * 1000, 1)
        if isinstance(result, GuidelinesResult):
            failed_checks = sum(
                1 for check in result.checks if check.status == GuidelineStatus.FAIL
            )
            record = AgentExecutionRecord(
                agent_name=result.agent,
                base_url=agent.base_url,
                card_url=agent.card_url,
                skills=agent.skills,
                status=AgentStatus.COMPLETED,
                latency_ms=latency_ms,
                summary=result.summary,
                findings_count=failed_checks,
                dropped_unverified_count=result.dropped_unverified_count,
                files_inspected=[result.file_path] if result.file_path else [],
            )
        else:
            record = AgentExecutionRecord(
                agent_name=result.agent,
                base_url=agent.base_url,
                card_url=agent.card_url,
                skills=agent.skills,
                status=AgentStatus.COMPLETED,
                latency_ms=latency_ms,
                summary=result.summary,
                findings_count=len(result.findings),
                dropped_unverified_count=result.dropped_unverified_count,
                files_inspected=result.files_inspected,
            )
        return record, result
    except TimeoutError:
        latency_ms = round((time.perf_counter() - start) * 1000, 1)
        return (
            AgentExecutionRecord(
                agent_name=agent.card.name,
                base_url=agent.base_url,
                card_url=agent.card_url,
                skills=agent.skills,
                status=AgentStatus.TIMED_OUT,
                latency_ms=latency_ms,
                error=f"Timed out after {timeout_seconds}s.",
            ),
            None,
        )
    except ValidationError as exc:
        latency_ms = round((time.perf_counter() - start) * 1000, 1)
        return (
            AgentExecutionRecord(
                agent_name=agent.card.name,
                base_url=agent.base_url,
                card_url=agent.card_url,
                skills=agent.skills,
                status=AgentStatus.FAILED,
                latency_ms=latency_ms,
                error=f"Invalid {expected_schema} artifact: {exc}",
            ),
            None,
        )
    except Exception as exc:
        latency_ms = round((time.perf_counter() - start) * 1000, 1)
        return (
            AgentExecutionRecord(
                agent_name=agent.card.name,
                base_url=agent.base_url,
                card_url=agent.card_url,
                skills=agent.skills,
                status=AgentStatus.FAILED,
                latency_ms=latency_ms,
                error=str(exc),
            ),
            None,
        )


async def delegate_reviews(
    agents: list[DiscoveredAgent],
    task_input: ReviewTaskInput,
    timeout_seconds: float = 60.0,
    httpx_clients: dict[str, httpx.AsyncClient] | None = None,
) -> tuple[
    list[AgentExecutionRecord],
    list[AgentReviewResult],
    GuidelinesResult | None,
]:
    """Delegate review tasks concurrently to all discovered specialist agents."""
    logger = get_logger("orchestrator")
    tasks = [
        _invoke_one(
            agent,
            task_input=task_input,
            timeout_seconds=timeout_seconds,
            httpx_client=(httpx_clients or {}).get(agent.base_url),
        )
        for agent in agents
    ]
    outcomes = await asyncio.gather(*tasks)

    records: list[AgentExecutionRecord] = []
    reviews: list[AgentReviewResult] = []
    guidelines: GuidelinesResult | None = None
    for record, outcome in outcomes:
        records.append(record)
        if isinstance(outcome, GuidelinesResult):
            guidelines = outcome
        elif outcome is not None:
            reviews.append(outcome)
        log_event(
            logger,
            "agent_delegation_finished",
            trace_id=task_input.trace_id,
            agent=record.agent_name,
            status=record.status.value,
            latency_ms=record.latency_ms,
            findings_count=record.findings_count,
            error=record.error,
        )

    return records, reviews, guidelines