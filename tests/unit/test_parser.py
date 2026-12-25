from __future__ import annotations

import pytest

from pr_intelligence.orchestrator.parser import InvalidPRURLError, parse_pr_url


@pytest.mark.parametrize(
    ("raw_url", "expected"),
    [
        ("https://github.com/pallets/flask/pull/5660", ("pallets", "flask", 5660)),
        ("https://github.com/pallets/flask/pull/5660/", ("pallets", "flask", 5660)),
        ("https://github.com/pallets/flask/pull/5660/files", ("pallets", "flask", 5660)),
        ("https://github.com/pallets/flask/pull/5660/commits", ("pallets", "flask", 5660)),
        (
            "https://github.com/pallets/flask/pull/5660?tab=diff#discussion_r1",
            ("pallets", "flask", 5660),
        ),
        ("https://www.github.com/acme/demo/pull/42", ("acme", "demo", 42)),
        ("http://github.com/acme/demo/pull/7", ("acme", "demo", 7)),
        ("https://github.com/acme/demo.git/pull/9", ("acme", "demo", 9)),
        ("  https://github.com/acme/demo/pull/12  ", ("acme", "demo", 12)),
    ],
)
def test_parse_pr_url_accepts_valid_github_pr_urls(
    raw_url: str,
    expected: tuple[str, str, int],
) -> None:
    parsed = parse_pr_url(raw_url)
    assert (parsed.owner, parsed.repo, parsed.pr_number) == expected


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "   ",
        "not-a-url",
        "ftp://github.com/acme/demo/pull/1",
        "https://evil.com/github.com/acme/demo/pull/1",
        "https://sub.github.com/acme/demo/pull/1",
        "https://github.com/acme/demo/issues/1",
        "https://github.com/acme/demo/pulls",
        "https://github.com/acme/demo/pull/abc",
        "https://github.com/acme/demo/pull/0",
        "https://github.com/acme/demo/pull/-5",
        "https://github.com/acme",
        "https://github.com/../demo/pull/1",
        "https://github.com/acme/../pull/1",
    ],
)
def test_parse_pr_url_rejects_invalid_urls(bad_url: str) -> None:
    with pytest.raises(InvalidPRURLError):
        parse_pr_url(bad_url)
