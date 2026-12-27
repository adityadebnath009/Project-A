import json
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, TextContent

from pr_intelligence.schemas.pr import FileContent, PRDiff, PRMetadata, RepoTree


class MCPClientError(Exception):
    """Raised when an MCP server connection or tool call fails."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)

_MAX_SSE_EVENT_SIZE = 16 * 1024 * 1024  # 16 MB for large recursive repo trees


def _format_exception(exc: BaseException) -> str:
    """Unwrap ExceptionGroup/TaskGroup wrappers so real root errors surface."""
    if isinstance(exc, BaseExceptionGroup):
        leaves: list[str] = []
        for sub in exc.exceptions:
            leaves.append(_format_exception(sub))
        return "; ".join(leaves) or str(exc)
    return str(exc)


def _extract_error_text(result: CallToolResult) -> str:
    parts = [
        block.text for block in result.content if isinstance(block, TextContent)
    ]
    return "\n".join(parts) or "MCP tool returned an error"


def _extract_payload(result: CallToolResult, tool_name: str) -> dict[str, Any]:
    if result.is_error:
        raise MCPClientError(f"{tool_name} failed: {_extract_error_text(result)}")

    if result.structured_content is not None:
        return dict(result.structured_content)

    for block in result.content:
        if isinstance(block, TextContent):
            try:
                data = json.loads(block.text)
            except json.JSONDecodeError as exc:
                raise MCPClientError(
                    f"{tool_name} returned invalid JSON"
                ) from exc
            if isinstance(data, dict):
                return data

    raise MCPClientError(f"{tool_name} returned no structured JSON payload")


class GitHubMCPClient:
    def __init__(self, server_url: str, timeout_seconds: float = 30.0) -> None:
        self._server_url = server_url
        self._timeout_seconds = timeout_seconds

    
    async def list_tools(self) -> list[str]:
        try:
            async with (
                streamable_http_client(
                    self._server_url,
                    max_sse_event_size=_MAX_SSE_EVENT_SIZE,
                ) as (
                    read_stream,
                    write_stream,
                ),
                ClientSession(read_stream, write_stream) as session,
            ):
                await session.initialize()
                response = await session.list_tools()
                return [tool.name for tool in response.tools]
        except Exception as exc:
            raise MCPClientError(
                f"Failed to list MCP Tools: {_format_exception(exc)}"
            ) from exc

    async def _call_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> dict[str, Any]:
        try:
            async with streamable_http_client(
                self._server_url,
                max_sse_event_size=_MAX_SSE_EVENT_SIZE,
            ) as (
                read_stream,
                write_stream,
            ), ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                result = await session.call_tool(
                    tool_name,
                    arguments=arguments,
                    read_timeout_seconds=self._timeout_seconds,
                )
        except Exception as exc:
            raise MCPClientError(
                f"Failed to call MCP tool {tool_name!r}: {_format_exception(exc)}"
            ) from exc
        return _extract_payload(result, tool_name)

    async def get_pull_request(
        self,
        owner: str,
        repo: str,
        pr_number: int,
    ) -> PRMetadata:
        data = await self._call_tool(
            "get_pull_request",
            {"owner": owner, "repo": repo, "pr_number": pr_number},
        )
        return PRMetadata.model_validate(data)

    async def get_pr_diff(
        self,
        owner: str,
        repo: str,
        pr_number: int,
    ) -> PRDiff:
        data = await self._call_tool(
            "get_pr_diff",
            {"owner": owner, "repo": repo, "pr_number": pr_number},
        )
        return PRDiff.model_validate(data)

    async def get_file_content(
        self,
        owner: str,
        repo: str,
        path: str,
        ref: str,
    ) -> FileContent:
        data = await self._call_tool(
            "get_file_content",
            {"owner": owner, "repo": repo, "path": path, "ref": ref},
        )
        return FileContent.model_validate(data)

    async def get_repository_tree(
        self,
        owner: str,
        repo: str,
        ref: str,
    ) -> RepoTree:
        data = await self._call_tool(
            "get_repository_tree",
            {"owner": owner, "repo": repo, "ref": ref},
        )
        return RepoTree.model_validate(data)