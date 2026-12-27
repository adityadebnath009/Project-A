from __future__ import annotations

from pr_intelligence.agents.guidelines.graph import select_contributing_path
from pr_intelligence.agents.guidelines.verifier import (
    is_quote_grounded,
    verify_guideline_checks,
)
from pr_intelligence.schemas.review import GuidelineStatus, RawGuidelineCheck


def test_select_contributing_path_priority_and_fallback() -> None:
    assert (
        select_contributing_path(["docs/CONTRIBUTING.md", "CONTRIBUTING.rst"])
        == "CONTRIBUTING.rst"
    )
    assert (
        select_contributing_path(
            ["src/pkg/contributing.md", "docs/guide/contributing.rst"]
        )
        == "src/pkg/contributing.md"
    )
    assert (
        select_contributing_path(
            ["nested/deep/contributing.md", ".github/CONTRIBUTING.md"]
        )
        == ".github/CONTRIBUTING.md"
    )
    assert select_contributing_path(["README.md", "src/app.py"]) is None


def test_is_quote_grounded_exact_normalized_and_hallucinated() -> None:
    doc = (
        "Before opening a PR:\n"
        "- Add tests that demonstrate the correct behavior of the change.\n"
        "- Add an entry in CHANGES.rst summarizing the change.\n"
    )
    assert is_quote_grounded("Add tests that demonstrate the correct behavior", doc)
    # Whitespace and case normalized
    assert is_quote_grounded("add  an entry in   changes.rst summarizing", doc)
    # Empty quote rejected
    assert not is_quote_grounded("   ", doc)
    # Completely invented rule rejected
    assert not is_quote_grounded("All PRs must include a Loom video demo.", doc)
    # Short ungrounded phrase rejected (below min fallback tokens)
    assert not is_quote_grounded("use docker", doc)


def test_verify_guideline_checks_drops_ungrounded_quotes() -> None:
    doc = "Please add unit tests and update CHANGES.rst for user-facing changes."
    raw = [
        RawGuidelineCheck(
            rule="Add unit tests",
            status=GuidelineStatus.FAIL,
            guideline_quote="add unit tests",
            evidence="No test files in diff.",
            note="Changed files only touch source code.",
        ),
        RawGuidelineCheck(
            rule="Include benchmark chart",
            status=GuidelineStatus.FAIL,
            guideline_quote="Include a flamegraph benchmark chart in every PR.",
            evidence="No chart attached.",
            note="Invented rule.",
        ),
    ]
    verified, dropped = verify_guideline_checks(raw, doc)
    assert len(verified) == 1
    assert dropped == 1
    assert verified[0].rule == "Add unit tests"
    assert verified[0].verified is True
