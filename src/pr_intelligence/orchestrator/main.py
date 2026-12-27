from __future__ import annotations

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from pr_intelligence.config import Settings, get_settings
from pr_intelligence.orchestrator.parser import InvalidPRURLError
from pr_intelligence.orchestrator.service import review_pr
from pr_intelligence.schemas.report import ReviewReport
from pr_intelligence.shared.mcp_client import GitHubMCPClient, MCPClientError


class ReviewRequest(BaseModel):
    pr_url: str = Field(min_length=1)


def create_app(
    settings: Settings | None = None,
    mcp_client: GitHubMCPClient | None = None,
    httpx_clients: dict[str, httpx.AsyncClient] | None = None,
) -> FastAPI:
    resolved_settings = settings or get_settings()
    app = FastAPI(title="PR Intelligence — Orchestrator", version="0.1.0")

    @app.get("/health")
    async def health() -> dict[str, object]:
        return {
            "status": "ok",
            "service": "orchestrator",
            "specialist_urls": resolved_settings.parsed_specialist_urls(),
        }

    @app.post("/review", response_model=ReviewReport)
    async def review_endpoint(payload: ReviewRequest) -> ReviewReport:
        try:
            return await review_pr(
                payload.pr_url,
                settings=resolved_settings,
                mcp_client=mcp_client,
                httpx_clients=httpx_clients,
            )
        except InvalidPRURLError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except MCPClientError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    return app


if __name__ == "__main__":
    settings = get_settings()
    uvicorn.run(
        create_app(settings=settings),
        host=settings.orchestrator_host,
        port=settings.orchestrator_port,
    )