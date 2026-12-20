


from pydantic import BaseModel, Field


class ParsedPR(BaseModel):
    owner: str
    repo: str
    pr_number: int = Field(gt=0)


class PRMetadata(BaseModel):
    owner: str
    repo: str
    pr_number: int

    title: str
    body: str = ""

    state: str
    author: str

    base_branch: str
    head_branch: str
    head_sha: str

    html_url: str

    changed_files_count: int = Field(ge=0)
    additions: int = Field(ge=0)
    deletions: int = Field(ge=0)


class ChangedFile(BaseModel):
    filename: str
    status: str

    additions: int = Field(default=0, ge = 0)
    deletions: int = Field(default=0, ge = 0)

    patch: str | None = None
    line_numbered_patch: str = ""

    changed_lines: list[int] = Field(default_factory=list)

    skipped_reason: str | None = None


class PRDiff(BaseModel):
    owner: str
    repo: str
    pr_number: int

    files: list[ChangedFile] = Field(default_factory=list)
    skipped_files: list[str] = Field(default_factory=list)

    truncated: bool = False
    total_diff_chars: int = Field(default=0, ge=0)


class FileContent(BaseModel):
    owner: str
    repo: str

    path: str
    ref: str
    content: str

    size_bytes: int = Field(ge=0)
    truncated: bool = False


class RepoTree(BaseModel):
    owner: str
    repo: str
    ref: str

    paths: list[str] = Field(default_factory=list)
    truncated: bool = False