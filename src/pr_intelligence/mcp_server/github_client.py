import base64
from typing import Any, Self
from urllib.parse import quote

import httpx

from pr_intelligence.config import Settings
from pr_intelligence.mcp_server.diff_processor import process_changed_files
from pr_intelligence.schemas.pr import FileContent, PRDiff, PRMetadata, RepoTree

GITHUB_API_BASE_URL = "https://api.github.com"

class GitHubAPIError(Exception):
    def __init__(self, message: str, status_code: int | None = None) ->None:
        self.message = message
        self.status_code = status_code
        super().__init__(message)



class GitHubClient:
    def __init__(self, settings: Settings, http_client: httpx.AsyncClient | None = None):
        self._settings = settings
        self._owns_client = http_client is None
        self._headers = self._build_headers(settings)


        if http_client is not None:
            self._client = http_client
        else:
            self._client = httpx.AsyncClient(
                base_url=GITHUB_API_BASE_URL,
                headers=self._headers,
                timeout=settings.github_timeout_seconds,
            )

    @staticmethod
    def _build_headers(settings: Settings) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "pr-intelligence",
        }
        if settings.github_token is not None:
            token = settings.github_token.get_secret_value().strip()
            if token:
                headers["Authorization"] = f"Bearer {token}"
        return headers

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.aclose()


    @staticmethod
    def _validate_repo_args(
        owner: str,
        repo: str,
        pr_number: int | None = None,
    ) -> None:
        for label, value in (("owner", owner), ("repo", repo)):
            if not value or not value.strip() or "/" in value or ".." in value:
                raise GitHubAPIError(
                    f"Invalid {label}: {value!r}",
                    status_code=400,
                )
        if pr_number is not None and pr_number <= 0:
            raise GitHubAPIError("pr_number must be positive", status_code=400)

    async def _get_json(
        self,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> Any:
        try:
            response = await self._client.get(
                path,
                params=params,
                headers=self._headers,
            )
        except httpx.TimeoutException as exc:
            raise GitHubAPIError("GitHub API request timed out") from exc
        except httpx.RequestError as exc:
            raise GitHubAPIError(f"GitHub API request failed: {exc}") from exc

        if response.status_code == 404:
            raise GitHubAPIError(
                "Resource not found (check owner/repo/PR/path/ref or repo visibility)",
                status_code=404,
            )

        if response.status_code in (403, 429):
            if response.headers.get("x-ratelimit-remaining") == "0":
                reset_at = response.headers.get("x-ratelimit-reset", "unknown")
                raise GitHubAPIError(
                    f"GitHub API rate limit exceeded (resets at epoch {reset_at})",
                    status_code=response.status_code,
                )
            raise GitHubAPIError(
                f"GitHub API access forbidden ({response.status_code})",
                status_code=response.status_code,
            )

        if response.status_code >= 400:
            raise GitHubAPIError(
                f"GitHub API returned {response.status_code}",
                status_code=response.status_code,
            )

        try:
            return response.json()
        except ValueError as exc:
            raise GitHubAPIError(
                "GitHub API returned invalid JSON",
                status_code=response.status_code,
            ) from exc



    async def get_pull_request(
    self,
    owner: str,
    repo: str,
    pr_number: int,
    ) -> PRMetadata:
        self._validate_repo_args(owner, repo, pr_number)
        data = await self._get_json(f"/repos/{owner}/{repo}/pulls/{pr_number}")
        return PRMetadata(
            owner=owner,
            repo=repo,
            pr_number=pr_number,
            title=data["title"],
            body=data.get("body") or "",
            state=data["state"],
            author=data["user"]["login"],
            base_branch=data["base"]["ref"],
            head_branch=data["head"]["ref"],
            head_sha=data["head"]["sha"],
            html_url=data["html_url"],
            changed_files_count=int(data["changed_files"]),
            additions=int(data["additions"]),
            deletions=int(data["deletions"]),
        )

    async def get_pr_diff(
    self,
    owner: str,
    repo: str,
    pr_number: int,
) -> PRDiff:
        self._validate_repo_args(owner, repo, pr_number)
        raw_files: list[dict[str, Any]] = []

        for page in range(1, 31):
            batch = await self._get_json(
                f"/repos/{owner}/{repo}/pulls/{pr_number}/files",
                params={"per_page": 100, "page": page},
            )
            if not isinstance(batch, list):
                raise GitHubAPIError("Unexpected response format for PR files")
            raw_files.extend(batch)
            if len(batch) < 100:
                break

        return process_changed_files(
            owner=owner,
            repo=repo,
            pr_number=pr_number,
            raw_files=raw_files,
            max_diff_chars=self._settings.max_diff_chars,
        )
    async def get_file_content(
        self,
        owner: str,
        repo: str,
        path: str,
        ref: str,
    ) -> FileContent:
        self._validate_repo_args(owner, repo)
        clean_path = path.lstrip("/")
        if not clean_path or ".." in clean_path.split("/"):
            raise GitHubAPIError(f"Invalid file path: {path!r}", status_code=400)
        if not ref or not ref.strip():
            raise GitHubAPIError(f"Invalid ref: {ref!r}", status_code=400)

        encoded_path = quote(clean_path, safe="/")
        data = await self._get_json(
            f"/repos/{owner}/{repo}/contents/{encoded_path}",
            params={"ref": ref},
        )

        if isinstance(data, list):
            raise GitHubAPIError(
                f"Path points to a directory, not a file: {clean_path}",
                status_code=400,
            )

        if data.get("encoding") != "base64" or "content" not in data:
            raise GitHubAPIError(
                f"File content unavailable or too large for inline fetch: {clean_path}",
                status_code=422,
            )

        raw_bytes = base64.b64decode(data["content"])
        if b"\x00" in raw_bytes:
            raise GitHubAPIError(
                f"Binary file cannot be decoded as text: {clean_path}",
                status_code=422,
            )

        text = raw_bytes.decode("utf-8", errors="replace")
        truncated = False
        if len(text) > self._settings.max_file_chars:
            text = text[: self._settings.max_file_chars]
            truncated = True

        return FileContent(
            owner=owner,
            repo=repo,
            path=clean_path,
            ref=ref,
            content=text,
            size_bytes=len(raw_bytes),
            truncated=truncated,
        )

    async def get_repository_tree(
        self,
        owner: str,
        repo: str,
        ref: str,
    ) -> RepoTree:
        self._validate_repo_args(owner, repo)
        if not ref or not ref.strip():
            raise GitHubAPIError(f"Invalid ref: {ref!r}", status_code=400)

        encoded_ref = quote(ref, safe="")
        data = await self._get_json(
            f"/repos/{owner}/{repo}/git/trees/{encoded_ref}",
            params={"recursive": 1},
        )

        paths = [
            entry["path"]
            for entry in data.get("tree", [])
            if entry.get("type") == "blob" and "path" in entry
        ]
        return RepoTree(
            owner=owner,
            repo=repo,
            ref=ref,
            paths=paths,
            truncated=bool(data.get("truncated", False)),
        )