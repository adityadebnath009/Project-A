from __future__ import annotations

from pr_intelligence.schemas.pr import ChangedFile, FileContent, PRDiff
from pr_intelligence.schemas.review import RawFinding, Severity
from pr_intelligence.shared.verifier import verify_findings


def _sample_diff() -> PRDiff:
    return PRDiff(
        owner="acme",
        repo="demo",
        pr_number=1,
        files=[
            ChangedFile(
                filename="src/auth.py",
                status="modified",
                line_numbered_patch=(
                    "  41 |  def check(user):\n"
                    "  42 | +    if not user:\n"
                    "  43 | +        return False\n"
                    "  44 |  return True"
                ),
                changed_lines=[42, 43],
            ),
            ChangedFile(
                filename="package-lock.json",
                status="modified",
                skipped_reason="lockfile",
            ),
        ],
    )


def test_verify_findings_keeps_grounded_and_drops_hallucinations() -> None:
    raw = [
        RawFinding(
            title="Grounded finding with normalized path",
            severity=Severity.HIGH,
            file="./src/auth.py",
            line=42,
            category="logic",
            evidence="if not user:",
            recommendation="Verify empty user behavior.",
        ),
        RawFinding(
            title="Whole-file finding allows line None",
            severity=Severity.LOW,
            file="src/auth.py",
            line=None,
            category="maintainability",
            evidence="def check(user):",
            recommendation="Document return contract.",
        ),
        RawFinding(
            title="Unknown file dropped",
            severity=Severity.HIGH,
            file="src/billing.py",
            line=10,
            category="logic",
            evidence="if not user:",
            recommendation="N/A",
        ),
        RawFinding(
            title="Far-away line dropped",
            severity=Severity.MEDIUM,
            file="src/auth.py",
            line=200,
            category="logic",
            evidence="if not user:",
            recommendation="N/A",
        ),
        RawFinding(
            title="Fabricated evidence dropped",
            severity=Severity.CRITICAL,
            file="src/auth.py",
            line=42,
            category="logic",
            evidence="eval(request.body)",
            recommendation="N/A",
        ),
        RawFinding(
            title="Skipped file rejected",
            severity=Severity.LOW,
            file="package-lock.json",
            line=1,
            category="maintainability",
            evidence="lock",
            recommendation="N/A",
        ),
    ]

    kept, dropped = verify_findings(raw, _sample_diff())

    assert len(kept) == 2
    assert all(f.verified is True for f in kept)
    assert dropped == 4


def test_verify_findings_accepts_line_in_fetched_extra_file() -> None:
    extra = [
        FileContent(
            owner="acme",
            repo="demo",
            path="src/helpers.py",
            ref="abc123",
            content="line1\nline2\ndef helper(x):\n    return x * 2\n",
            size_bytes=44,
        )
    ]
    raw = [
        RawFinding(
            title="Issue in fetched helper",
            severity=Severity.MEDIUM,
            file="src/helpers.py",
            line=4,
            category="edge_case",
            evidence="return x * 2",
            recommendation="Guard against None input.",
        )
    ]

    kept, dropped = verify_findings(raw, _sample_diff(), extra_files=extra)

    assert len(kept) == 1
    assert kept[0].verified is True
    assert dropped == 0
