from __future__ import annotations

from enum import Enum
from typing import TypedDict

from pydantic import BaseModel, Field

from pr_intelligence.schemas.pr import FileContent, PRDiff, PRMetadata


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFORMATIONAL = "informational"

class GuidelineStatus(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"
class _FindingFields(BaseModel):
    title: str
    severity: Severity
    file: str
    line: int | None = Field(default=None, gt=0)
    category: str
    evidence: str
    recommendation: str


class RawFinding(_FindingFields):
    """Finding emitted by the LLM before deterministic verification."""


class Finding(_FindingFields):
    """Verified application-level finding exchanged inside A2A artifacts."""

    verified: bool = False
    sources: list[str] = Field(default_factory=list)


class ContextRequest(BaseModel):
    file_path: str
    reason: str


class ContextPlan(BaseModel):
    """Pass 1 structured output listing extra files to fetch via MCP."""

    requests: list[ContextRequest] = Field(default_factory=list)


class RawAgentReviewResult(BaseModel):
    """Pass 2 structured output produced directly by the specialist LLM."""

    summary: str
    findings: list[RawFinding] = Field(default_factory=list)


class ReviewTaskInput(BaseModel):
    """Application payload sent inside an A2A task message to a specialist agent."""

    owner: str
    repo: str
    pr_number: int = Field(gt=0)
    trace_id: str | None = None
    metadata: PRMetadata | None = None
    diff: PRDiff | None = None


class AgentReviewResult(BaseModel):
    """Final validated review artifact returned by a specialist agent over A2A."""

    agent: str
    summary: str
    findings: list[Finding] = Field(default_factory=list)
    files_inspected: list[str] = Field(default_factory=list)
    dropped_unverified_count: int = Field(default=0, ge=0)

class RawGuidelineCheck(BaseModel):
    rule: str
    status: GuidelineStatus
    guideline_quote: str
    evidence: str
    note: str

class GuidelineCheck(RawGuidelineCheck):
    verified: bool = False

class RawGuidelinesEvaluation(BaseModel):
    summary: str
    checks: list[RawGuidelineCheck] = Field(default_factory=list)

class GuidelinesResult(BaseModel):
    agent: str = "guidelines-agent"
    found: bool
    file_path: str | None = None
    ref_used: str | None = None
    summary: str
    checks: list[GuidelineCheck] = Field(default_factory=list)
    dropped_unverified_count: int = Field(default = 0, ge=0)




