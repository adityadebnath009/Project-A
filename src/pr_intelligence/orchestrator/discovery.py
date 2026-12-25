from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

import httpx
from a2a.client import A2ACardResolver
from a2a.types import AgentCard

from pr_intelligence.logging import get_logger, log_event
from pr_intelligence.schemas.report import AgentExecutionRecord, AgentStatus

AGENT_CARD_PATH = "/.well-known/agent-card.json"

@dataclass
class DiscoveredAgent:
    base_url: str
    card_url: str
    card: AgentCard
    skills: list[str]
    discovery_ms: float



async def _discover_one(
        base_url: str,
         timeout_seconds: float,
        httpx_client: httpx.AsyncClient | None = None,
) -> DiscoveredAgent | AgentExecutionRecord:
    clean_url = base_url.rstrip("/")
    card_url = f"{clean_url}{AGENT_CARD_PATH}"

    start = time.perf_counter()

    try:
        if httpx_client is not None:
            resolver = A2ACardResolver(httpx_client=httpx_client, base_url=clean_url)
            card = await asyncio.wait_for(
                resolver.get_agent_card(), timeout=timeout_seconds
            )
        else:
            async with httpx.AsyncClient(timeout=timeout_seconds) as hc:
                resolver = A2ACardResolver(httpx_client=hc, base_url=clean_url)
                card = await asyncio.wait_for(
                    resolver.get_agent_card(), timeout=timeout_seconds
                )
    except TimeoutError:
        latency_ms = round((time.perf_counter() - start) * 1000, 1)
        return AgentExecutionRecord(
            agent_name=clean_url,
            base_url=clean_url,
            card_url=card_url,
            status=AgentStatus.TIMED_OUT,
            latency_ms=latency_ms,
            error="Agent Card discovery timed out.",
        )
    except Exception as exc:
        latency_ms = round((time.perf_counter() - start) * 1000, 1)
        return AgentExecutionRecord(
            agent_name=clean_url,
            base_url=clean_url,
            card_url=card_url,
            status=AgentStatus.UNAVAILABLE,
            latency_ms=latency_ms,
            error=f"Agent unavailable during discovery: {exc}",
        )

    latency_ms = round((time.perf_counter() - start) * 1000, 1)
    skills = [s.id for s in card.skills]
    return DiscoveredAgent(
        base_url=clean_url,
        card_url=card_url,
        card=card,
        skills=skills,
        discovery_ms=latency_ms,
    )

async def discover_agents(
    base_urls: list[str],
    timeout_seconds: float = 10.0,
    httpx_clients: dict[str, httpx.AsyncClient] | None = None,
) -> tuple[list[DiscoveredAgent], list[AgentExecutionRecord]]:
    """Discover specialist agents concurrently via A2A Agent Cards."""
    logger = get_logger("orchestrator")
    tasks = [
        _discover_one(
            url,
            timeout_seconds=timeout_seconds,
            httpx_client=(httpx_clients or {}).get(url.rstrip("/")),
        )
        for url in base_urls
    ]
    results = await asyncio.gather(*tasks)

    discovered: list[DiscoveredAgent] = []
    unavailable: list[AgentExecutionRecord] = []
    for item in results:
        if isinstance(item, DiscoveredAgent):
            discovered.append(item)
            log_event(
                logger,
                "agent_discovered",
                agent=item.card.name,
                card_url=item.card_url,
                skills=item.skills,
                latency_ms=item.discovery_ms,
            )
        else:
            unavailable.append(item)
            log_event(
                logger,
                "agent_discovery_failed",
                base_url=item.base_url,
                status=item.status.value,
                error=item.error,
            )

    return discovered, unavailable