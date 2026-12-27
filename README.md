<div align="center">

# PR Intelligence

**A protocol-driven multi-agent pull request review system.**

Built around real **Agent2Agent (A2A)** interoperability, a shared read-only **Model Context Protocol (MCP)** server, bounded **LangGraph** workflows, and deterministic verification.

</div>

---

<div align="center">

## What It Does

PR Intelligence takes a public GitHub pull request URL and produces a **consolidated, evidence-grounded review report** covering functional code quality, application security, and repository contribution guidelines.

Instead of feeding a raw diff into a single prompt, the system coordinates **independent specialist agents** over open protocols, retrieves only the repository context needed, **fact-checks every finding and guideline quote against real source text**, deduplicates overlapping results, and degrades gracefully whenever a component fails or times out.

</div>

---

<div align="center">

## End-to-End Architecture

</div>

```mermaid
flowchart TD
    User(["User"]) -->|"Public GitHub PR URL"| Orch["Orchestrator Agent<br/>(Deterministic Coordinator)"]

    Orch -->|"1. Validate PR URL"| Parser["URL Parser"]
    Orch -->|"2. Dynamic A2A Discovery<br/>/.well-known/agent-card.json"| CR["Code Review Agent<br/>(Independent A2A Service)"]
    Orch -->|"2. Dynamic A2A Discovery<br/>/.well-known/agent-card.json"| SEC["Security Agent<br/>(Independent A2A Service)"]
    Orch -->|"2. Dynamic A2A Discovery<br/>/.well-known/agent-card.json"| GUIDE["Guidelines Agent<br/>(Independent A2A Service)"]

    Orch -->|"3. Fetch PR metadata + diff once<br/>MCP Streamable HTTP (/mcp)"| MCP["Shared GitHub MCP Server<br/>(Read-Only, Holds Token)"]

    Orch ==>|"4. Concurrent A2A Delegation<br/>JSON-RPC /a2a"| CR
    Orch ==>|"4. Concurrent A2A Delegation<br/>JSON-RPC /a2a"| SEC
    Orch ==>|"4. Concurrent A2A Delegation<br/>JSON-RPC /a2a"| GUIDE

    CR -->|"5. Follow-up context<br/>(0–3 files at head SHA)"| MCP
    SEC -->|"5. Follow-up context<br/>(0–3 files at head SHA)"| MCP
    GUIDE -->|"5. Tree + CONTRIBUTING guide<br/>(pinned to base branch)"| MCP

    MCP -->|"Read-Only REST"| GH[("GitHub API")]

    CR -.->|"6. A2A Artifact<br/>AgentReviewResult JSON"| Agg["Evidence-First Aggregator<br/>& Report Builder"]
    SEC -.->|"6. A2A Artifact<br/>AgentReviewResult JSON"| Agg
    GUIDE -.->|"6. A2A Artifact<br/>GuidelinesResult JSON"| Agg
    Agg --> Report(["Consolidated Report<br/>(Findings, Guidelines, Trace, Markdown, JSON)"])
```

<div align="center">

### Inside Each Specialist Agent

The **Code Review** and **Security** specialists share an identical bounded, 2-pass workflow inside their own processes (differing only in prompts, Agent Card, and identity). The **Guidelines Agent** runs a dedicated 1-pass workflow pinned to the repository's **base branch** so a pull request cannot weaken the rules it is checked against.

</div>

```mermaid
flowchart LR
    S(["A2A Task<br/>(Code / Security)"]) --> Load["load_pr_context<br/>(reuse shared PR<br/>or fetch via MCP)"]
    Load --> Plan["plan_context_requests<br/>(LLM Pass 1:<br/>0–3 extra files)"]
    Plan -->|"requests > 0"| Fetch["fetch_mcp_context<br/>(MCP get_file_content<br/>at head_sha)"]
    Plan -->|"requests == 0"| Analyze["analyze<br/>(LLM Pass 2:<br/>structured findings)"]
    Fetch --> Analyze
    Analyze --> Verify["verify<br/>(deterministic file,<br/>line & evidence check)"]
    Verify --> E(["Verified A2A<br/>Artifact"])
```

```mermaid
flowchart LR
    GS(["A2A Task<br/>(Guidelines)"]) --> GLoad["load_pr_context"]
    GLoad --> GFind["find_and_fetch_guidelines<br/>(get_repository_tree +<br/>direct probe fallback<br/>at base_branch)"]
    GFind -->|"not found"| GEnd(["found: false<br/>(0 LLM calls)"])
    GFind -->|"CONTRIBUTING.*"| GEval["evaluate_guidelines<br/>(1 LLM call:<br/>pass / fail / unknown)"]
    GEval --> GVer["verify_guidelines<br/>(deterministic quote<br/>grounding check)"]
    GVer --> GOut(["Verified<br/>GuidelinesResult"])
```

---

<div align="center">

## How Everything Works

### Two Separate Protocol Planes

PR Intelligence separates **agent coordination** from **external data access**:

| Plane | Protocol | Responsibility |
| --- | --- | --- |
| **Collaboration Plane** | **A2A (Agent2Agent)** | Dynamic Agent Card discovery, JSON-RPC task delegation, formal task lifecycle (`submitted` → `working` → `completed` / `failed`), and artifact exchange |
| **Capability Plane** | **MCP (Model Context Protocol)** | Uniform, read-only access to GitHub PR metadata, line-numbered diffs, file contents, and repository file trees |

---

### Core Components

#### 1. Orchestrator Agent
A **deterministic coordinator** (no LLM calls) responsible for the entire review lifecycle:
- **Strict URL validation:** Parses and allows only valid `github.com` pull request URLs (rejects spoofed hosts, traversal paths, non-PR URLs, and invalid numbers).
- **Dynamic discovery:** Queries each specialist's standard `/.well-known/agent-card.json` endpoint to learn its capabilities and `/a2a` endpoint dynamically.
- **Fetch once, share widely:** Retrieves PR metadata and line-numbered diff once via MCP and embeds them in the A2A task payload to avoid redundant GitHub requests.
- **Concurrent execution:** Dispatches A2A tasks to all three specialists in parallel with per-agent timeouts, routing each returned artifact by advertised skill ID (`AgentReviewResult` vs. `GuidelinesResult`).
- **Fault isolation:** If a specialist is unreachable, crashes, times out, or returns an invalid artifact, the healthy specialist's results still flow into the final report.
- **Traceability:** Generates a `trace_id` propagated across services and records per-agent status, latency, counts, dropped findings, and errors.

#### 2. Specialist Agents
All three specialists are **independent, isolated services** with zero imports between them and strictly non-overlapping domains:

| Agent | Domain Focus | Explicitly Excluded |
| --- | --- | --- |
| **Code Review Agent** | Logic errors, wrong conditions, edge cases, exception handling, regressions, maintainability | Security vulnerabilities, injection, auth/authz, secrets |
| **Security Agent** | Injection flaws (SQLi, command, XSS, SSRF, traversal), authentication/authorization, secret exposure, insecure input/deserialization, unsafe configuration | General style, naming, formatting, non-security refactoring |
| **Guidelines Agent** | Checks the PR against the repository's `CONTRIBUTING` guide fetched from the **base branch** (`pass` / `fail` / `unknown` rule checklist) | Code/security bugs, rules requiring CI/tests (marked `unknown`), merge verdicts |

The Code Review and Security specialists execute **at most 2 LLM calls** and **at most 3 MCP file fetches** (pinned to `head_sha`). The Guidelines Agent inspects `get_repository_tree` (falling back to direct priority probes when large repo trees fail or truncate), skips the LLM completely when no guide exists, otherwise makes **1 LLM call** and deterministically verifies every quoted rule against the base-branch document.

#### 3. Shared Read-Only GitHub MCP Server & Client
One centralized MCP server exposes **exactly four read-only tools** over Streamable HTTP:

| Tool | Purpose |
| --- | --- |
| `get_pull_request` | Pull request metadata (title, description, branches, `head_sha`, change counts) |
| `get_pr_diff` | Paginated changed files with noise filtering, new-file line numbering, and truncation budgets |
| `get_file_content` | Single-file UTF-8 fetch pinned to `ref` with base64 decoding, binary/directory rejection, and size limits |
| `get_repository_tree` | Recursive repository file listing (files only, preserving truncation state) |

Neither the Orchestrator, the specialist agents, nor any LLM ever contacts GitHub directly or holds GitHub credentials. The LLM **never invokes the network** — it proposes structured file paths, and deterministic code fetches them through the MCP client.

---

### Context Engineering (No Vector DB Required)

Rather than dumping entire repositories or adding unnecessary vector storage, the system applies four deterministic context-engineering controls:

1. **Noise filtering:** Lockfiles, minified bundles, source maps, generated files, and binaries are excluded from review prompts and explicitly recorded as `skipped_files`.
2. **Line-numbered diffs:** Every added and context line is prefixed with its exact new-file line number (`42 | +...`), preventing classic unified-diff line-counting errors.
3. **Bounded just-in-time context:** Specialists inspect the diff first and request only up to **3** additional files at the PR's exact `head_sha` when needed.
4. **Hard character budgets:** Configurable ceilings cap total diff size and individual file size, flagging truncation explicitly in the report.

---

### Protocol vs. Application Data

- **A2A** owns transport, discovery, task state transitions, and artifact envelopes.
- **Structured schemas** validate the JSON payload carried inside each A2A artifact (`ReviewTaskInput` in; `AgentReviewResult` for code/security reviews, `GuidelinesResult` for contribution guidelines).
- Every code/security finding carries a severity (`critical`, `high`, `medium`, `low`, `informational`), file, optional line (`null` allowed for whole-file issues), category, verbatim quoted `evidence`, recommendation, deterministic `verified` flag, and contributing `sources`.
- Every guideline check stays cleanly separated in `guidelines.checks[]` with `rule`, `status` (`pass`, `fail`, or `unknown`), verbatim `guideline_quote`, PR `evidence`, `note`, and deterministic `verified` flag.

---

### Security & Prompt-Injection Defense

PR descriptions, diffs, and repository files are treated as **untrusted input**. Protection uses **defense in depth**:

1. **Hard capability boundary:** The MCP server exposes **zero write tools** — even a successful prompt injection cannot approve PRs, post comments, or modify code.
2. **Credential isolation:** GitHub credentials reside exclusively inside the MCP server process and never enter agent prompts, artifacts, or logs.
3. **Instruction separation & fencing:** Trusted rules live in system instructions; every external GitHub field is wrapped in `<untrusted_data>` tags with closing-tag escaping to hinder tag breakouts.
4. **Resource caps:** Strict limits bound diff size, file size, follow-up file count, retries, and request timeouts.

*(Delimiter fencing is treated as a soft reduction layer — the read-only MCP boundary and token isolation are the real security guarantee.)*

---

### Deterministic Finding Verification

Model output is never trusted blindly. The LLM outputs a **`RawFinding`** schema that **cannot set `verified`**. Before any finding leaves a specialist, a deterministic verifier enforces three gates:

1. **File gate:** The reported file must exist in the PR's changed files or fetched context files (with normalized paths).
2. **Line gate:** If a line number is provided, it must fall within the changed hunk window (or valid bounds of a fetched file).
3. **Evidence gate:** The quoted `evidence` snippet must match (after whitespace normalization or high token overlap) actual text in that file.

Findings failing any check are **dropped**, and the count is surfaced transparently as `dropped_unverified_count`.

The **Guidelines Agent** applies the same anti-hallucination discipline via a **quote gate**: any rule whose `guideline_quote` does not match actual text inside the fetched base-branch `CONTRIBUTING` document (after whitespace/case normalization or ≥ 70% overlap for multi-word quotes) is dropped and counted in `dropped_unverified_count`.

---

### Evidence-First Deduplication & Honest Reporting

Merging duplicate findings across agents **never** relies on title similarity alone — two distinct bugs in the same file can easily share a generic title like *"Missing null check"*.

Two findings merge only when:
- They reference the **same normalized file**,
- Their line numbers are within **±2 lines** (or both are whole-file), **and**
- Their quoted **evidence** matches or strongly overlaps.

When merged, the aggregator keeps the **higher severity**, retains the richer evidence and recommendation, and combines contributing `sources`.

`overall_status` strictly reflects **execution health** (`complete`, `partial`, or `failed`) — the system intentionally does **not** issue merge approvals or compliance verdicts, because it does not execute test suites or inspect CI. Guideline checks requiring test runs, CI status, or human judgment are marked `unknown`.

---

### Reliability Model

| Failure Scenario | System Behavior |
| --- | --- |
| Specialist unreachable during discovery | Marked `unavailable`; healthy specialists still execute |
| Discovery or execution exceeds timeout | Marked `timed_out`; healthy specialists still complete |
| Specialist internal error or crash | Task transitions to `failed`; error captured in trace |
| Invalid or malformed artifact payload | Rejected during schema validation; marked `failed` |
| Missing/binary/oversized follow-up file | Individual fetch logged and skipped; review continues |
| All specialists fail or are unavailable | Returns clean degraded report (`overall_status: failed`) without crashing |
| Malformed PR URL or upstream MCP error | Fails fast with explicit, sanitized error messages |

---

### Intentional Design Choices & Boundaries

- **Hub-and-spoke A2A over free-form debate:** Code review decomposes cleanly into parallel specialist domains. Fixed fan-out avoids runaway token loops, false consensus, and nondeterministic debugging.
- **No persistent database or RAG pipeline:** Pull request review is a stateless, one-shot workflow. Omitting databases and embeddings keeps the architecture focused on open protocols and deterministic grounding.
- **Custom read-only MCP server:** Guarantees a minimal 4-tool surface, enforces line-number preprocessing and noise filtering at the boundary, and isolates credentials cleanly.
- **Observed evaluation insight:** Live review of a real pure-refactor pull request (`pallets/flask#5660`) proved end-to-end parallelism, zero dropped unverified lines, and clean domain separation (`security-agent` reported 0 findings), while also exposing severity inflation and false positives on intentional `NotImplementedError()` base methods and framework-guaranteed defaults with smaller models — motivating targeted prompt tuning and structured golden-PR evaluation.

---

### Planned Evolution (Beyond Core MVP)

Because discovery, execution, and tooling sit behind **A2A** and **MCP**, future capabilities extend the system without redesigning the core:

- **Evaluation suite:** Golden diff fixtures measuring recall, false-positive rate, grounding rate, prompt-injection resistance, and latency across models.
- **Logical grouping & dependency ordering:** Organizing findings into feature cohorts and foundational-first walkthroughs.
- **Bounded 1-hop specialist escalation:** Strictly one-way, cycle-free escalation (e.g., Code Review → Security) with a fail-open timeout.
- **Additional specialist agents:** Independently deployed A2A services (including agents built in other frameworks) registered purely by URL.
- **Human-approved GitHub actions:** Explicit human-confirmed comment posting — never automatic approvals.

</div>
