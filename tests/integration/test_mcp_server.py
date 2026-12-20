from __future__ import annotations

import base64

import httpx
import httpx2
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from pr_intelligence.config import Settings
from pr_intelligence.mcp_server.github_client import GitHubClient
from pr_intelligence.mcp_server.server import create_app, create_mcp_server
from pr_intelligence.schemas.pr import FileContent, PRDiff, PRMetadata, RepoTree
from pr_intelligence.shared.mcp_client import MCPClientError, _extract_payload

EXPECTED_TOOLS = [
    "get_pull_request",
    "get_pr_diff",
    "get_file_content",
    "get_repository_tree",
]


def _github_handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/repos/acme/demo/pulls/42":
        return httpx.Response(
            200,
            json={
                "title": "Add auth guard",
                "body": None,
                "state": "open",
                "user": {"login": "alice"},
                "base": {"ref": "main"},
                "head": {"ref": "feat/auth", "sha": "deadbeef"},
                "html_url": "https://github.com/acme/demo/pull/42",
                "changed_files": 1,
                "additions": 2,
                "deletions": 1,
            },
        )
    if path == "/repos/acme/demo/pulls/42/files":
        return httpx.Response(
            200,
            json=[
                {
                    "filename": "auth.py",
                    "status": "modified",
                    "additions": 2,
                    "deletions": 1,
                    "patch": "@@ -10,2 +10,3 @@\n def check(u):\n-    return True\n+    if not u:\n+        return False",
                }
            ],
        )
    if path == "/repos/acme/demo/contents/auth.py":
        return httpx.Response(
            200,
            json={
                "encoding": "base64",
                "content": base64.b64encode(b"def check(u): pass").decode(),
            },
        )
    if path == "/repos/acme/demo/git/trees/deadbeef":
        return httpx.Response(
            200,
            json={
                "truncated": False,
                "tree": [
                    {"path": "auth.py", "type": "blob"},
                    {"path": "src", "type": "tree"},
                ],
            },
        )
    return httpx.Response(404, json={"message": "Not Found"})


@pytest.mark.asyncio
async def test_health_endpoint_reports_four_tools() -> None:
    settings = Settings(mcp_host="127.0.0.1", mcp_port=8003)
    app = create_app(settings=settings)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1:8003",
    ) as client:
        response = await client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["tools"] == EXPECTED_TOOLS


@pytest.mark.asyncio
async def test_mcp_streamable_http_roundtrip_and_tool_error() -> None:
    settings = Settings(mcp_host="127.0.0.1", mcp_port=8003)
    async with httpx.AsyncClient(
        base_url="https://api.github.com",
        transport=httpx.MockTransport(_github_handler),
    ) as mock_hc:
        mock_gh = GitHubClient(settings, http_client=mock_hc)
        mcp = create_mcp_server(settings=settings, github_client=mock_gh)
        app = mcp.streamable_http_app(stateless_http=True, host="127.0.0.1")

        async with mcp.session_manager.run():
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="http://127.0.0.1:8003",
            ) as asgi_client:
                async with streamable_http_client(
                    "http://127.0.0.1:8003/mcp",
                    http_client=asgi_client,
                ) as (read_stream, write_stream):
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()

                        listed = (await session.list_tools()).tools
                        assert [t.name for t in listed] == EXPECTED_TOOLS
                        assert all(
                            t.annotations is not None
                            and t.annotations.read_only_hint is True
                            and t.annotations.destructive_hint is False
                            for t in listed
                        )

                        pr = PRMetadata.model_validate(
                            _extract_payload(
                                await session.call_tool(
                                    "get_pull_request",
                                    {"owner": "acme", "repo": "demo", "pr_number": 42},
                                ),
                                "get_pull_request",
                            )
                        )
                        assert pr.head_sha == "deadbeef"
                        assert pr.body == ""

                        diff = PRDiff.model_validate(
                            _extract_payload(
                                await session.call_tool(
                                    "get_pr_diff",
                                    {"owner": "acme", "repo": "demo", "pr_number": 42},
                                ),
                                "get_pr_diff",
                            )
                        )
                        assert diff.files[0].changed_lines == [11, 12]

                        fc = FileContent.model_validate(
                            _extract_payload(
                                await session.call_tool(
                                    "get_file_content",
                                    {
                                        "owner": "acme",
                                        "repo": "demo",
                                        "path": "auth.py",
                                        "ref": "deadbeef",
                                    },
                                ),
                                "get_file_content",
                            )
                        )
                        assert fc.content == "def check(u): pass"

                        tree = RepoTree.model_validate(
                            _extract_payload(
                                await session.call_tool(
                                    "get_repository_tree",
                                    {
                                        "owner": "acme",
                                        "repo": "demo",
                                        "ref": "deadbeef",
                                    },
                                ),
                                "get_repository_tree",
                            )
                        )
                        assert tree.paths == ["auth.py"]

                        with pytest.raises(MCPClientError) as err_info:
                            _extract_payload(
                                await session.call_tool(
                                    "get_pull_request",
                                    {"owner": "acme", "repo": "demo", "pr_number": 999},
                                ),
                                "get_pull_request",
                            )
                        assert "Resource not found" in err_info.value.message
