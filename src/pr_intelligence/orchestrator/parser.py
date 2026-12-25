from __future__ import annotations

import re
from urllib.parse import urlparse

from pr_intelligence.schemas.pr import ParsedPR

ALLOWED_HOSTS = frozenset({"github.com", "www.github.com"})
_PR_PATH_RE = re.compile(r"^/([^/]+)/([^/]+)/pull/(\d+)(?:/.*)?$")


class InvalidPRURLError(ValueError):
    """Raised when the submitted string is not a valid public GitHub PR URL."""


def parse_pr_url(raw_url: str) -> ParsedPR:
    """Validate and parse a public GitHub pull request URL into ParsedPR."""
    url = raw_url.strip()
    if not url:
        raise InvalidPRURLError("PR URL cannot be empty.")

    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise InvalidPRURLError("PR URL must use http or https.")

    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_HOSTS:
        raise InvalidPRURLError("Only github.com pull request URLs are supported.")

    match = _PR_PATH_RE.match(parsed.path)
    if not match:
        raise InvalidPRURLError(
            "URL must match https://github.com/<owner>/<repo>/pull/<number>."
        )

    owner, repo, pr_num_str = match.groups()
    repo = repo.removesuffix(".git")
    if ".." in owner or ".." in repo or not owner or not repo:
        raise InvalidPRURLError("Invalid owner or repository name in PR URL.")

    pr_number = int(pr_num_str)
    if pr_number <= 0:
        raise InvalidPRURLError("Pull request number must be positive.")

    return ParsedPR(owner=owner, repo=repo, pr_number=pr_number)