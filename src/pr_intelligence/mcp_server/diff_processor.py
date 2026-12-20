from __future__ import annotations

import fnmatch
import re
from pathlib import PurePosixPath
from typing import Any

from pr_intelligence.schemas.pr import ChangedFile, PRDiff

SKIP_FILENAMES = frozenset(
    {
        "package-lock.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        "uv.lock",
        "poetry.lock",
        "cargo.lock",
        "go.sum",
        "composer.lock",
    }
)

SKIP_PATTERNS = (
    "*.lock",
    "*.min.js",
    "*.min.css",
    "*.map",
    "*.pb.go",
    "*_pb2.py",
    "*.generated.*",
)

HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
TRUNCATION_MARKER = "\n... [diff truncated]"


def should_skip_file(filename: str, patch: str | None) -> str | None:
    """Return a skip reason for noisy/non-reviewable files, or None to keep."""
    normalized = filename.lower()
    basename = PurePosixPath(normalized).name

    if basename in SKIP_FILENAMES:
        return "lockfile"

    if any(
        fnmatch.fnmatch(normalized, pattern) or fnmatch.fnmatch(basename, pattern)
        for pattern in SKIP_PATTERNS
    ):
        return "generated_or_minified"

    if not patch:
        return "binary_or_too_large"

    return None


def annotate_patch(patch: str) -> tuple[str, list[int]]:
    """Prefix unified diff lines with new-file line numbers.

    Returns the annotated patch string and the list of added new-file line numbers.
    """
    annotated_lines: list[str] = []
    changed_lines: list[int] = []
    new_line: int | None = None

    for line in patch.splitlines():
        match = HUNK_HEADER_RE.match(line)
        if match:
            new_line = int(match.group(1))
            annotated_lines.append(line)
            continue

        if new_line is None:
            annotated_lines.append(line)
            continue

        if line.startswith("+"):
            annotated_lines.append(f"{new_line:4d} | {line}")
            changed_lines.append(new_line)
            new_line += 1
        elif line.startswith("-") or line.startswith("\\"):
            annotated_lines.append(f"     | {line}")
        else:
            annotated_lines.append(f"{new_line:4d} | {line}")
            new_line += 1

    return "\n".join(annotated_lines), changed_lines


def _truncate_annotated_patch(
    annotated: str,
    max_chars: int,
) -> tuple[str, list[int]]:
    """Trim an annotated patch cleanly on a newline boundary and recompute changed_lines."""
    if max_chars <= len(TRUNCATION_MARKER):
        return "", []

    budget = max_chars - len(TRUNCATION_MARKER)
    kept_lines: list[str] = []
    kept_changed_lines: list[int] = []
    used = 0

    for line in annotated.splitlines():
        line_cost = len(line) + (1 if kept_lines else 0)
        if used + line_cost > budget:
            break
        kept_lines.append(line)
        used += line_cost

        # Re-extract line number if this kept line is an added line ("  42 | +code")
        if " | +" in line:
            prefix = line.split(" | ", 1)[0].strip()
            if prefix.isdigit():
                kept_changed_lines.append(int(prefix))

    if not kept_lines:
        return "", []

    return "\n".join(kept_lines) + TRUNCATION_MARKER, kept_changed_lines


def process_changed_files(
    owner: str,
    repo: str,
    pr_number: int,
    raw_files: list[dict[str, Any]],
    max_diff_chars: int,
) -> PRDiff:
    """Convert raw GitHub PR /files entries into a filtered, line-numbered PRDiff."""
    files: list[ChangedFile] = []
    skipped_files: list[str] = []
    total_diff_chars = 0
    truncated = False

    for raw in raw_files:
        filename = raw["filename"]
        status = raw.get("status", "modified")
        additions = int(raw.get("additions", 0))
        deletions = int(raw.get("deletions", 0))
        patch = raw.get("patch")

        skip_reason = should_skip_file(filename, patch)
        if skip_reason is not None:
            skipped_files.append(filename)
            files.append(
                ChangedFile(
                    filename=filename,
                    status=status,
                    additions=additions,
                    deletions=deletions,
                    patch=patch,
                    skipped_reason=skip_reason,
                )
            )
            continue

        assert patch is not None  # guaranteed by should_skip_file
        annotated, changed_lines = annotate_patch(patch)
        remaining = max_diff_chars - total_diff_chars

        if remaining <= 0:
            truncated = True
            skipped_files.append(filename)
            files.append(
                ChangedFile(
                    filename=filename,
                    status=status,
                    additions=additions,
                    deletions=deletions,
                    patch=patch,
                    skipped_reason="diff_truncated",
                )
            )
            continue

        if len(annotated) > remaining:
            truncated = True
            annotated, changed_lines = _truncate_annotated_patch(annotated, remaining)
            if not annotated:
                skipped_files.append(filename)
                files.append(
                    ChangedFile(
                        filename=filename,
                        status=status,
                        additions=additions,
                        deletions=deletions,
                        patch=patch,
                        skipped_reason="diff_truncated",
                    )
                )
                continue

        total_diff_chars += len(annotated)
        files.append(
            ChangedFile(
                filename=filename,
                status=status,
                additions=additions,
                deletions=deletions,
                patch=patch,
                line_numbered_patch=annotated,
                changed_lines=changed_lines,
            )
        )

    return PRDiff(
        owner=owner,
        repo=repo,
        pr_number=pr_number,
        files=files,
        skipped_files=skipped_files,
        truncated=truncated,
        total_diff_chars=total_diff_chars,
    )