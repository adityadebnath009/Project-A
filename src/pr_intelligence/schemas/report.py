from enum import Enum

from pydantic import BaseModel, Field

from pr_intelligence.schemas.pr import PRMetadata
from pr_intelligence.schemas.review import Finding, GuidelinesResult


class AgentStatus(str, Enum):
    COMPLETED = "completed"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    UNAVAILABLE = "unavailable"


class AgentExecutionRecord(BaseModel):
    agent_name: str 
    base_url: str
    card_url: str | None = None
    skills: list[str] = Field(default_factory=list)
    status: AgentStatus
    latency_ms : float = 0.0
    summary: str = ""
    findings_count: int = 0
    dropped_unverified_count: int = 0
    files_inspected: list[str] = Field(default_factory=list)
    error: str | None =None




class ExecutionTrace(BaseModel):
    trace_id: str
    pr_url: str
    owner: str
    repo: str
    pr_number: int
    head_sha: str
    skipped_files: list[str] = Field(default_factory=list)
    diff_truncated: bool = False
    total_duration_ms: float = 0.0
    agents: list[AgentExecutionRecord] = Field(default_factory=list)


class ReviewReport(BaseModel):
    pr_metadata: PRMetadata
    overall_status: str
    summary: str
    guidelines: GuidelinesResult | None = None
    findings: list[Finding] = Field(default_factory=list)
    severity_counts: dict[str, int] = Field(default_factory=dict)
    trace: ExecutionTrace
    markdown_report: str





    
