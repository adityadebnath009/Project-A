from __future__ import annotations

import uvicorn
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import (
    add_a2a_routes_to_fastapi,
    create_agent_card_routes,
    create_jsonrpc_routes,
)
from a2a.server.tasks import InMemoryTaskStore
from fastapi import FastAPI
from langchain_core.language_models.chat_models import BaseChatModel

from pr_intelligence.agents.code_review.agent_card import build_agent_card
from pr_intelligence.agents.code_review.executor import CodeReviewExecutor
from pr_intelligence.agents.code_review.graph import build_code_review_graph
from pr_intelligence.config import Settings, get_settings
from pr_intelligence.shared.mcp_client import GitHubMCPClient


def create_app(
    settings: Settings | None = None,
    model: BaseChatModel | None = None,
    mcp_client: GitHubMCPClient | None = None,
) -> FastAPI:
    resolved_settings = settings or get_settings()
    agent_card = build_agent_card(resolved_settings.code_review_public_url)
    graph = build_code_review_graph(
        settings=resolved_settings,
        model=model,
        mcp_client=mcp_client,
    )

    request_handler = DefaultRequestHandler(
        agent_executor=CodeReviewExecutor(graph),
        task_store=InMemoryTaskStore(),
        agent_card=agent_card,
    )

    app = FastAPI(title="PR Intelligence — Code Review Agent", version="0.1.0")

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "code-review-agent"}

    agent_card_routes = create_agent_card_routes(
        agent_card,
        card_url="/.well-known/agent-card.json",
    )
    jsonrpc_routes = create_jsonrpc_routes(
        request_handler=request_handler,
        rpc_url="/a2a",
    )
    add_a2a_routes_to_fastapi(
        app,
        agent_card_routes=agent_card_routes,
        jsonrpc_routes=jsonrpc_routes,
    )
    return app


if __name__ == "__main__":
    settings = get_settings()
    uvicorn.run(
        create_app(settings=settings),
        host=settings.code_review_host,
        port=settings.code_review_port,
    )