from __future__ import annotations

import base64

import httpx
import pytest
from pydantic import SecretStr

from pr_intelligence.config import Settings
from pr_intelligence.mcp_server.github_client import GitHubAPIError, GitHubClient


def _make_mock_handler(seen_headers: list[dict[str, str]] | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        if seen_headers is not None:
            seen_headers.append(dict(request.headers))

        path = request.url.path
        raw_path = request.url.raw_path.decode()

        if path == "/repos/acme/demo/pulls/7":
            return httpx.Response(
                200,
                json={
                    "title": "Fix auth check",
                    "body": None,
                    "state": "open",
                    "user": {"login": "alice"},
                    "base": {"ref": "main"},
                    "head": {"ref": "feat/auth", "sha": "abc123def"},
                    "html_url": "https://github.com/acme/demo/pull/7",
                    "changed_files": 101,
                    "additions": 101,
                    "deletions": 0,
                },
            )
        if path == "/repos/acme/demo/pulls/7/files":
            page = request.url.params.get("page", "1")
            if page == "1":
                return httpx.Response(
                    200,
                    json=[
                        {
                            "filename": f"file_{i}.py",
                            "status": "modified",
                            "additions": 1,
                            "deletions": 0,
                            "patch": "@@ -1 +1 @@\n+x = 1",
                        }
                        for i in range(100)
                    ],
                )
            return httpx.Response(
                200,
                json=[
                    {
                        "filename": "file_100.py",
                        "status": "added",
                        "additions": 1,
                        "deletions": 0,
                        "patch": "@@ -0,0 +1 @@\n+y = 2",
                    }
                ],
            )
        if path == "/repos/acme/demo/contents/src/app.py":
            return httpx.Response(
                200,
                json={
                    "encoding": "base64",
                    "content": base64.b64encode(b"print('hello world')").decode(),
                },
            )
        if path == "/repos/acme/demo/contents/src":
            return httpx.Response(200, json=[{"name": "app.py"}])
        if path == "/repos/acme/demo/contents/bin.dat":
            return httpx.Response(
                200,
                json={
                    "encoding": "base64",
                    "content": base64.b64encode(b"abc\x00def").decode(),
                },
            )
        if raw_path.startswith("/repos/acme/demo/git/trees/feat%2Fauth"):
            return httpx.Response(
                200,
                json={
                    "truncated": False,
                    "tree": [
                        {"path": "src", "type": "tree"},
                        {"path": "src/app.py", "type": "blob"},
                    ],
                },
            )
        if path == "/repos/acme/demo/pulls/404":
            return httpx.Response(404, json={"message": "Not Found"})
        if path == "/repos/acme/demo/pulls/403":
            return httpx.Response(
                403,
                headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "99999"},
            )
        return httpx.Response(500)

    return handler


@pytest.mark.asyncio
async def test_get_pull_request_and_no_auth_header_when_empty_token() -> None:
    seen_headers: list[dict[str, str]] = []
    settings = Settings(github_token=SecretStr(""))
    async with httpx.AsyncClient(
        base_url="https://api.github.com",
        transport=httpx.MockTransport(_make_mock_handler(seen_headers)),
    ) as hc:
        async with GitHubClient(settings, http_client=hc) as client:
            pr = await client.get_pull_request("acme", "demo", 7)

    assert pr.body == ""
    assert pr.head_sha == "abc123def"
    assert pr.author == "alice"
    assert all("authorization" not in h for h in seen_headers)


@pytest.mark.asyncio
async def test_get_pr_diff_paginates_across_multiple_pages() -> None:
    settings = Settings(github_token=SecretStr("ghp_test_token"))
    seen_headers: list[dict[str, str]] = []
    async with httpx.AsyncClient(
        base_url="https://api.github.com",
        transport=httpx.MockTransport(_make_mock_handler(seen_headers)),
    ) as hc:
        async with GitHubClient(settings, http_client=hc) as client:
            diff = await client.get_pr_diff("acme", "demo", 7)

    assert len(diff.files) == 101
    assert diff.files[0].changed_lines == [1]
    assert seen_headers[0]["authorization"] == "Bearer ghp_test_token"


@pytest.mark.asyncio
async def test_get_file_content_decodes_truncates_and_rejects_invalid_targets() -> None:
    settings = Settings(max_file_chars=10)
    async with httpx.AsyncClient(
        base_url="https://api.github.com",
        transport=httpx.MockTransport(_make_mock_handler()),
    ) as hc:
        async with GitHubClient(settings, http_client=hc) as client:
            fc = await client.get_file_content("acme", "demo", "src/app.py", "feat/auth")
            assert fc.truncated is True
            assert fc.content == "print('hel"

            with pytest.raises(GitHubAPIError) as dir_err:
                await client.get_file_content("acme", "demo", "src", "feat/auth")
            assert dir_err.value.status_code == 400

            with pytest.raises(GitHubAPIError) as bin_err:
                await client.get_file_content("acme", "demo", "bin.dat", "feat/auth")
            assert bin_err.value.status_code == 422

            with pytest.raises(GitHubAPIError):
                await client.get_file_content("acme", "demo", "../secret", "feat/auth")


@pytest.mark.asyncio
async def test_get_repository_tree_encodes_ref_and_filters_blobs() -> None:
    settings = Settings()
    async with httpx.AsyncClient(
        base_url="https://api.github.com",
        transport=httpx.MockTransport(_make_mock_handler()),
    ) as hc:
        async with GitHubClient(settings, http_client=hc) as client:
            tree = await client.get_repository_tree("acme", "demo", "feat/auth")

    assert tree.paths == ["src/app.py"]
    assert tree.truncated is False


@pytest.mark.asyncio
async def test_error_mapping_and_input_validation() -> None:
    settings = Settings()
    async with httpx.AsyncClient(
        base_url="https://api.github.com",
        transport=httpx.MockTransport(_make_mock_handler()),
    ) as hc:
        async with GitHubClient(settings, http_client=hc) as client:
            with pytest.raises(GitHubAPIError) as err_404:
                await client.get_pull_request("acme", "demo", 404)
            assert err_404.value.status_code == 404

            with pytest.raises(GitHubAPIError) as err_403:
                await client.get_pull_request("acme", "demo", 403)
            assert err_403.value.status_code == 403
            assert "rate limit" in err_403.value.message.lower()

            with pytest.raises(GitHubAPIError):
                await client.get_pull_request("../evil", "demo", 1)
