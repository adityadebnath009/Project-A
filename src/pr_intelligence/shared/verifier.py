from __future__ import annotations

import re

from pr_intelligence.schemas.pr import FileContent, PRDiff
from pr_intelligence.schemas.review import Finding, RawFinding

_TOKEN_RE = re.compile(r"[a-z0-9_]{3,}")


def _normalize_path(path: str) -> str:
    normalized = path.strip().replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized.lstrip("/")


def _normalize_text(text: str) -> str:
    return " ".join(text.split()).lower()


def _tokenize(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


def _is_line_valid(
    line: int,
    norm_file: str,
    diff_map: dict[str, tuple[set[int], str]],
    fetched_map: dict[str, tuple[int, str]],
    line_tolerance: int,
) -> bool:
    if norm_file in diff_map:
        changed_lines, _ = diff_map[norm_file]
        if any(abs(line - changed) <= line_tolerance for changed in changed_lines):
            return True

    if norm_file in fetched_map:
        line_count, _ = fetched_map[norm_file]
        if 1 <= line <= line_count:
            return True

    return False


def _is_evidence_grounded(evidence: str, corpus: str) -> bool:
    norm_ev = _normalize_text(evidence)
    if not norm_ev:
        return False

    norm_corpus = _normalize_text(corpus)
    if norm_ev in norm_corpus:
        return True

    ev_tokens = _tokenize(evidence)
    if not ev_tokens:
        return False

    corpus_tokens = _tokenize(corpus)
    overlap = len(ev_tokens & corpus_tokens) / len(ev_tokens)
    return overlap >= 0.6


def verify_findings(
    raw_findings: list[RawFinding],
    diff: PRDiff,
    extra_files: list[FileContent] | None = None,
    line_tolerance: int = 3,
) -> tuple[list[Finding], int]:
    """Keep only findings grounded in actual PR diff or fetched file content."""
    diff_map: dict[str, tuple[set[int], str]] = {}
    for changed in diff.files:
        if changed.skipped_reason is None and changed.line_numbered_patch:
            diff_map[_normalize_path(changed.filename)] = (
                set(changed.changed_lines),
                changed.line_numbered_patch,
            )

    fetched_map: dict[str, tuple[int, str]] = {}
    for fc in extra_files or []:
        fetched_map[_normalize_path(fc.path)] = (
            len(fc.content.splitlines()),
            fc.content,
        )

    verified: list[Finding] = []
    dropped = 0

    for raw in raw_findings:
        norm_file = _normalize_path(raw.file)
        if norm_file not in diff_map and norm_file not in fetched_map:
            dropped += 1
            continue

        if raw.line is not None and not _is_line_valid(
            raw.line, norm_file, diff_map, fetched_map, line_tolerance
        ):
            dropped += 1
            continue

        corpus_parts: list[str] = []
        if norm_file in diff_map:
            corpus_parts.append(diff_map[norm_file][1])
        if norm_file in fetched_map:
            corpus_parts.append(fetched_map[norm_file][1])

        if not _is_evidence_grounded(raw.evidence, "\n".join(corpus_parts)):
            dropped += 1
            continue

        verified.append(
            Finding(**raw.model_dump(), verified=True, sources=[])
        )

    return verified, dropped