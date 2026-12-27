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
from langchain_core.language_models import BaseChatModel

from pr_intelligence.agents.guidelines.executor import GuidelineExecutor
from pr_intelligence.agents.guidelines.graph import build_guidelines_graph
from pr_intelligence.agents.guidelines.agent_card import build_agent_card
from pr_intelligence.config import Settings, get_settings
from pr_intelligence.shared.mcp_client import GitHubMCPClient


def create_app(
        settings: Settings | None  = None,
        model: BaseChatModel | None = None,
        mcp_client: GitHubMCPClient | None = None):

    resolved_settings = settings or get_settings()
    agent_card = build_agent_card(
        resolved_settings.guidelines_public_url
    )
    compiled_graph = build_guidelines_graph(
        settings = resolved_settings,
        model = model,
        mcp_client= mcp_client,

    )

    request_handler = DefaultRequestHandler(
        agent_card = agent_card,
        agent_executor = GuidelineExecutor(graph=compiled_graph),
        task_store = InMemoryTaskStore(),

    )
    app = FastAPI(title="PR Intelligence - Guidelines Agent")

    @app.get("/health")
    async def healthy() -> dict[str, str]:
        return {"status":"ok", "service":"guidelines-agent"}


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
        host=settings.guidelines_host,
        port=settings.guidelines_port,
    )