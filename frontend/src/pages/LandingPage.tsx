import { useState } from "react";
import { TerminalWindow } from "../components/TerminalWindow";
import { TypewriterPrompt } from "../components/TypewriterPrompt";
import type { RoutePath } from "../components/Header";

const CTA_PHRASES = [
  "review a pull request?",
  "verify every finding?",
  "catch security risks?",
  "inspect real diff lines?",
] as const;

interface LandingPageProps {
  onNavigate: (path: RoutePath, sectionId?: string) => void;
}

interface PreviewFinding {
  id: string;
  file: string;
  line: number;
  title: string;
  severity: "high" | "med" | "low";
  severityLabel: string;
  severityColor: string;
  agent: string;
  lines: Array<{ num: number; code: string; highlight?: "add" | "risk" }>;
  recommendation: string;
}

const PREVIEW_FINDINGS: PreviewFinding[] = [
  {
    id: "timing",
    file: "src/flask/sansio/sessions.py",
    line: 198,
    title: "Cookie signature timing comparison",
    severity: "high",
    severityLabel: "[high]",
    severityColor: "text-[#fb923c]",
    agent: "security-agent",
    lines: [
      { num: 196, code: "  def verify_signature(self, value: str, sig: str) -> bool:" },
      { num: 197, code: "      expected = self._sign(value)" },
      { num: 198, code: "+     return expected == sig", highlight: "risk" },
      { num: 199, code: "      # fallback handled by caller" },
    ],
    recommendation:
      "Replace direct string equality (==) with hmac.compare_digest(expected, sig) to prevent timing side-channel leaks when validating session signatures.",
  },
  {
    id: "cache",
    file: "src/flask/app.py",
    line: 412,
    title: "Unbounded request context cache",
    severity: "med",
    severityLabel: "[med]",
    severityColor: "text-[#fbbf24]",
    agent: "code-review-agent",
    lines: [
      { num: 410, code: "  def push_context(self, key: str, value: Any) -> None:" },
      { num: 411, code: "      cache = self._ctx_cache" },
      { num: 412, code: "+     cache[key] = value", highlight: "risk" },
      { num: 413, code: "      return None" },
    ],
    recommendation:
      "Bound cache growth with an eviction policy (for example, collections.OrderedDict with a maximum size) or clear entries when the request context pops.",
  },
  {
    id: "encoding",
    file: "src/flask/helpers.py",
    line: 87,
    title: "Missing explicit encoding fallback",
    severity: "med",
    severityLabel: "[med]",
    severityColor: "text-[#fbbf24]",
    agent: "code-review-agent",
    lines: [
      { num: 85, code: "  def read_text_payload(path: Path) -> str:" },
      { num: 86, code: "      with path.open('r') as handle:" },
      { num: 87, code: "+         return handle.read()", highlight: "risk" },
      { num: 88, code: "      " },
    ],
    recommendation:
      "Pass encoding='utf-8' explicitly when opening text files so behavior does not vary across system locales or container environments.",
  },
  {
    id: "teardown",
    file: "tests/test_sessions.py",
    line: 54,
    title: "Redundant fixture teardown",
    severity: "low",
    severityLabel: "[low]",
    severityColor: "text-[#60a5fa]",
    agent: "code-review-agent",
    lines: [
      { num: 52, code: "  with app.test_client() as client:" },
      { num: 53, code: "      rv = client.get('/session')" },
      { num: 54, code: "+     client.__exit__(None, None, None)", highlight: "risk" },
      { num: 55, code: "      assert rv.status_code == 200" },
    ],
    recommendation:
      "Remove the manual __exit__ call inside the with block; the context manager handles teardown automatically even when assertions fail.",
  },
];

const PROTOCOL_FEATURES = [
  "Dynamic Agent Card discovery",
  "Concurrent specialist execution",
  "Single diff fetch via MCP",
  "Graceful partial degradation",
];

const SAFETY_ITEMS = [
  { num: "01", text: "Zero write tools exist" },
  { num: "02", text: "GitHub token isolated in MCP" },
  { num: "03", text: "Repo content fenced as untrusted data" },
  { num: "04", text: "3 deterministic verification gates" },
];

export function LandingPage({ onNavigate }: LandingPageProps) {
  const [selectedPreviewId, setSelectedPreviewId] = useState<string>(
    PREVIEW_FINDINGS[0].id
  );
  const activeFinding =
    PREVIEW_FINDINGS.find((item) => item.id === selectedPreviewId) ??
    PREVIEW_FINDINGS[0];

  return (
    <main className="pt-16">
      {/* 1. Hero Band (#0f0f0f) */}
      <section
        className="border-b border-hairline bg-[#0f0f0f] py-20 lg:py-28"
        id="product"
      >
        <div className="mx-auto grid max-w-7xl grid-cols-1 items-center gap-12 px-6 lg:grid-cols-12 lg:gap-10 lg:px-20">
          {/* Left Column (5 cols) */}
          <div className="flex flex-col items-start lg:col-span-5">
            <div className="font-label mb-6 flex items-center gap-2 text-xs tracking-tight text-[#90949c]">
              <span className="inline-block h-1.5 w-1.5 rounded-full bg-[#dafa9c]" />
              <span>$ a2a:3 agents · mcp:4 read-only tools</span>
            </div>
            <h1 className="font-headline mb-6 text-5xl leading-[0.98] text-[#f2f3f5] sm:text-6xl lg:text-[76px]">
              Code review wired through open protocols.
            </h1>
            <p className="font-body mb-8 max-w-xl text-base leading-[1.6] text-[#90949c]">
              Independent Code Review, Security, and Guidelines agents execute
              in parallel over A2A, inspect context via a shared read-only MCP
              server, and verify every finding and rule quote against real
              source text.
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <button
                className="font-label cursor-pointer rounded-[4px] bg-[#dafa9c] px-5 py-2.5 text-sm font-medium text-[#0f0f0f] transition-all duration-150 hover:bg-[#c8ec84] active:scale-95"
                onClick={() => onNavigate("/review")}
                type="button"
              >
                Review a PR
              </button>
              <a
                className="font-label rounded-[4px] border border-hairline bg-transparent px-5 py-2.5 text-sm text-[#f2f3f5] transition-all duration-150 hover:bg-[#17181a] active:scale-95"
                href="#protocol"
                onClick={(e) => {
                  e.preventDefault();
                  onNavigate("/", "protocol");
                }}
              >
                See architecture
              </a>
            </div>
          </div>

          {/* Right Column (7 cols) */}
          <div className="lg:col-span-7">
            <TerminalWindow
              headerBgClass="bg-[#0f0f0f]"
              rightSlot={
                <span className="font-label text-[11px] text-[#90949c]">
                  read-only
                </span>
              }
              title={
                <span className="text-[#90949c]">
                  pr-intelligence — illustrative preview
                </span>
              }
            >
              <div className="font-label border-b border-hairline bg-[#17181a] px-4 py-3 text-xs text-[#f2f3f5]">
                <span className="text-[#dafa9c]">$</span> pr-review
                https://github.com/org/repo/pull/42
              </div>

              <div className="font-label overflow-x-auto bg-[#0f0f0f] p-4 text-xs leading-6">
                <div className="flex text-[#90949c]">
                  <span className="w-9 shrink-0 select-none pr-3 text-right opacity-50">
                    39
                  </span>
                  <span className="w-4 shrink-0 select-none"> </span>
                  <span className="whitespace-pre">def get_user(uid: str):</span>
                </div>
                <div className="flex text-[#90949c]">
                  <span className="w-9 shrink-0 select-none pr-3 text-right opacity-50">
                    40
                  </span>
                  <span className="w-4 shrink-0 select-none"> </span>
                  <span className="whitespace-pre">
                    {"    cursor = db.connection.cursor()"}
                  </span>
                </div>
                <div className="flex bg-[#4ade80]/10 text-[#4ade80]">
                  <span className="w-9 shrink-0 select-none pr-3 text-right opacity-70">
                    41
                  </span>
                  <span className="w-4 shrink-0 select-none">+</span>
                  <span className="whitespace-pre">
                    {"    query_id = uid.strip()"}
                  </span>
                </div>
                <div className="flex bg-[#f87171]/15 text-[#f87171]">
                  <span className="w-9 shrink-0 select-none pr-3 text-right opacity-80">
                    42
                  </span>
                  <span className="w-4 shrink-0 select-none">+</span>
                  <span className="whitespace-pre">
                    {'    cursor.execute(f"SELECT * FROM users WHERE id={uid}")'}
                  </span>
                </div>
                <div className="flex text-[#90949c]">
                  <span className="w-9 shrink-0 select-none pr-3 text-right opacity-50">
                    43
                  </span>
                  <span className="w-4 shrink-0 select-none"> </span>
                  <span className="whitespace-pre">
                    {"    return cursor.fetchone()"}
                  </span>
                </div>

                {/* Anchored Inline Finding Box */}
                <div className="my-3 ml-6 rounded-[4px] border border-[#fb923c]/60 border-l-2 border-l-[#dafa9c] bg-[#17181a] p-3 sm:ml-9">
                  <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium text-[#fb923c]">
                      [high] SQL injection · verified · src/db.py:42
                    </span>
                    <span className="text-[11px] text-[#4ade80]">
                      PASS [verified]
                    </span>
                  </div>
                  <p className="font-body text-xs leading-relaxed text-[#90949c]">
                    Direct f-string interpolation into{" "}
                    <code className="font-label text-[#f2f3f5]">
                      cursor.execute()
                    </code>{" "}
                    allows arbitrary SQL execution. Use parameterized queries
                    instead.
                  </p>
                </div>
              </div>

              <div className="font-label flex flex-wrap items-center justify-between gap-2 border-t border-hairline bg-[#17181a] px-4 py-2.5 text-xs text-[#90949c]">
                <div className="flex flex-wrap items-center gap-4">
                  <span>
                    <span className="text-[#4ade80]">✓</span> code-review-agent{" "}
                    <span className="text-[#f2f3f5]">13.2s</span>
                  </span>
                  <span>
                    <span className="text-[#4ade80]">✓</span> security-agent{" "}
                    <span className="text-[#f2f3f5]">7.3s</span>
                  </span>
                  <span>
                    <span className="text-[#4ade80]">✓</span> guidelines-agent{" "}
                    <span className="text-[#f2f3f5]">4.1s</span>
                  </span>
                </div>
                <span className="text-[#f2f3f5]">0 dropped</span>
              </div>
            </TerminalWindow>
          </div>
        </div>
      </section>

      {/* 2. Live Workspace Preview Band (#17181a) */}
      <section className="border-b border-hairline bg-[#17181a] py-20 lg:py-24">
        <div className="mx-auto max-w-7xl px-6 lg:px-20">
          <div className="mb-10 flex flex-col justify-between gap-4 md:flex-row md:items-end">
            <div>
              <span className="font-label mb-2 block text-xs text-[#90949c]">
                ~/pr-intelligence/workspace
              </span>
              <h2 className="font-headline text-4xl leading-[1.05] text-[#f2f3f5] lg:text-[48px]">
                One report, verified line by line
              </h2>
            </div>
            <span className="font-label text-xs text-[#90949c]">
              sample UI preview · 4 findings · 3 gates passed
            </span>
          </div>

          <TerminalWindow
            className="bg-[#0f0f0f]"
            headerBgClass="bg-[#1f2023]"
            rightSlot={
              <span className="font-label text-xs text-[#90949c]">
                sha: 028160e4
              </span>
            }
            title={
              <span className="text-[#f2f3f5]">
                pallets/flask#5660 — consolidated report preview
              </span>
            }
          >
            <div className="grid grid-cols-1 lg:grid-cols-12">
              {/* Left Pane */}
              <div className="flex flex-col border-b border-hairline bg-[#17181a] lg:col-span-5 lg:border-r lg:border-b-0">
                <div className="font-label flex items-center gap-4 border-b border-hairline px-4 py-3 text-xs">
                  <span className="text-[#fb923c]">1 high</span>
                  <span className="text-[#fbbf24]">2 medium</span>
                  <span className="text-[#60a5fa]">1 low</span>
                </div>
                <div className="font-label divide-y divide-hairline text-xs">
                  {PREVIEW_FINDINGS.map((item) => {
                    const isSelected = item.id === activeFinding.id;
                    return (
                      <button
                        key={item.id}
                        className={`flex w-full cursor-pointer items-start justify-between gap-3 border-l-2 px-4 py-3.5 text-left transition-colors duration-150 ${
                          isSelected
                            ? "border-l-[#dafa9c] bg-[#1f2023]"
                            : "border-l-transparent bg-[#17181a] hover:bg-[#1f2023]/60"
                        }`}
                        onClick={() => setSelectedPreviewId(item.id)}
                        type="button"
                      >
                        <div className="min-w-0">
                          <div
                            className={`mb-1 truncate ${
                              isSelected
                                ? "font-medium text-[#f2f3f5]"
                                : "text-[#f2f3f5]"
                            }`}
                          >
                            {item.file}:{item.line}
                          </div>
                          <div className="text-[#90949c]">{item.title}</div>
                        </div>
                        <span className={`shrink-0 ${item.severityColor}`}>
                          {item.severityLabel}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Right Pane */}
              <div className="flex flex-col justify-between bg-[#0f0f0f] p-6 lg:col-span-7">
                <div>
                  <div className="font-label mb-4 flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="text-[#dafa9c]">
                      {activeFinding.file}:{activeFinding.line}
                    </span>
                    <span className="text-[#4ade80]">
                      verified · {activeFinding.agent}
                    </span>
                  </div>

                  <div className="font-label mb-5 overflow-x-auto rounded-[4px] border border-hairline bg-[#17181a] p-4 text-xs leading-6">
                    {activeFinding.lines.map((line) => (
                      <div
                        key={line.num}
                        className={
                          line.highlight === "risk"
                            ? "-mx-4 whitespace-pre bg-[#f87171]/10 px-4 text-[#f87171]"
                            : "whitespace-pre text-[#90949c]"
                        }
                      >
                        <span className="mr-3 inline-block w-8 select-none text-right opacity-60">
                          {line.num}
                        </span>
                        {line.code}
                      </div>
                    ))}
                  </div>

                  <h3 className="font-label mb-2 text-xs text-[#90949c]">
                    Recommendation
                  </h3>
                  <p className="font-body text-sm leading-[1.6] text-[#f2f3f5]">
                    {activeFinding.recommendation}
                  </p>
                </div>

                <div className="font-label mt-6 flex flex-wrap items-center justify-between gap-2 border-t border-hairline pt-4 text-xs text-[#90949c]">
                  <span>gate: file ✓ · line ✓ · evidence ✓</span>
                  <span>read-only</span>
                </div>
              </div>
            </div>
          </TerminalWindow>
        </div>
      </section>

      {/* 3. Two Protocol Planes Band (#0f0f0f) */}
      <section
        className="border-b border-hairline bg-[#0f0f0f] py-20 lg:py-24"
        id="protocol"
      >
        <div className="mx-auto max-w-7xl px-6 lg:px-20">
          <div className="mb-10">
            <span className="font-label mb-2 block text-xs text-[#90949c]">
              ~/pr-intelligence/architecture
            </span>
            <h2 className="font-headline text-4xl leading-[1.05] text-[#f2f3f5] lg:text-[48px]">
              A2A for coordination. MCP for access.
            </h2>
          </div>

          <div className="mb-6 overflow-x-auto rounded-[6px] border border-hairline bg-[#17181a] p-6 lg:p-8">
            <div className="font-label flex min-w-[780px] items-center justify-between gap-4 text-xs">
              <div className="shrink-0 rounded-[4px] border border-hairline bg-[#0f0f0f] px-4 py-3 text-center">
                <div className="font-medium text-[#f2f3f5]">Orchestrator</div>
                <div className="mt-0.5 text-[11px] text-[#90949c]">
                  merge + trace
                </div>
              </div>

              <div className="flex flex-1 flex-col items-center">
                <span className="mb-1 text-[11px] text-[#dafa9c]">[A2A]</span>
                <div className="flex w-full items-center">
                  <span className="h-1.5 w-1.5 rounded-full bg-[#dafa9c]" />
                  <div className="flex-1 border-t border-dashed border-hairline" />
                  <span className="text-[#90949c]">→</span>
                </div>
              </div>

              <div className="flex shrink-0 flex-col gap-3">
                <div className="flex items-center justify-between gap-6 rounded-[4px] border border-hairline bg-[#0f0f0f] px-4 py-2.5">
                  <span className="text-[#f2f3f5]">Code Review Agent</span>
                  <span className="text-[#dafa9c]">:8001</span>
                </div>
                <div className="flex items-center justify-between gap-6 rounded-[4px] border border-hairline bg-[#0f0f0f] px-4 py-2.5">
                  <span className="text-[#f2f3f5]">Security Agent</span>
                  <span className="text-[#dafa9c]">:8002</span>
                </div>
                <div className="flex items-center justify-between gap-6 rounded-[4px] border border-hairline bg-[#0f0f0f] px-4 py-2.5">
                  <span className="text-[#f2f3f5]">Guidelines Agent</span>
                  <span className="text-[#dafa9c]">:8004</span>
                </div>
              </div>

              <div className="flex flex-1 flex-col items-center">
                <span className="mb-1 text-[11px] text-[#dafa9c]">[MCP]</span>
                <div className="flex w-full items-center">
                  <span className="h-1.5 w-1.5 rounded-full bg-[#dafa9c]" />
                  <div className="flex-1 border-t border-dashed border-hairline" />
                  <span className="text-[#90949c]">→</span>
                </div>
              </div>

              <div className="shrink-0 rounded-[4px] border border-hairline bg-[#0f0f0f] px-4 py-3 text-center">
                <div className="font-medium text-[#f2f3f5]">
                  MCP Server <span className="text-[#dafa9c]">:8003</span>
                </div>
                <div className="mt-0.5 text-[11px] text-[#90949c]">
                  4 read-only tools
                </div>
              </div>

              <div className="flex w-10 shrink-0 items-center">
                <div className="flex-1 border-t border-hairline" />
                <span className="text-[#90949c]">→</span>
              </div>

              <div className="shrink-0 rounded-[4px] border border-hairline bg-[#0f0f0f] px-4 py-3 text-center">
                <div className="font-medium text-[#f2f3f5]">GitHub API</div>
                <div className="mt-0.5 text-[11px] text-[#90949c]">
                  GET /pulls
                </div>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {PROTOCOL_FEATURES.map((feature) => (
              <div
                key={feature}
                className="font-label rounded-[4px] border border-hairline bg-[#17181a] p-4 text-xs text-[#f2f3f5]"
              >
                <span className="mr-2 text-[#dafa9c]">→</span>
                {feature}
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 4. Safety & Verifier Band (#17181a) */}
      <section
        className="border-b border-hairline bg-[#17181a] py-20 lg:py-24"
        id="safety"
      >
        <div className="mx-auto grid max-w-7xl grid-cols-1 items-start gap-12 px-6 lg:grid-cols-12 lg:px-20">
          <div className="lg:col-span-6">
            <span className="font-label mb-2 block text-xs text-[#90949c]">
              ~/pr-intelligence/safety
            </span>
            <h2 className="font-headline mb-8 text-4xl leading-[1.05] text-[#f2f3f5] lg:text-[48px]">
              Read-only by construction
            </h2>
            <div className="divide-y divide-hairline border-t border-hairline">
              {SAFETY_ITEMS.map((item) => (
                <div key={item.num} className="flex items-baseline gap-5 py-4">
                  <span className="font-label text-xs text-[#dafa9c]">
                    {item.num}
                  </span>
                  <span className="font-body text-base text-[#f2f3f5]">
                    {item.text}
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div className="lg:col-span-6">
            <TerminalWindow
              className="bg-[#0f0f0f]"
              headerBgClass="bg-[#1f2023]"
              rightSlot={
                <span className="font-label text-xs text-[#90949c]">
                  File · Line · Evidence
                </span>
              }
              title={
                <span className="text-[#f2f3f5]">
                  verifier — RawFinding gates
                </span>
              }
            >
              <div className="font-label space-y-3.5 bg-[#0f0f0f] p-5 text-xs">
                <div className="flex items-center justify-between gap-4 rounded-[4px] border border-hairline bg-[#17181a] p-3">
                  <div>
                    <span className="font-medium text-[#4ade80]">
                      PASS [verified]
                    </span>
                    <span className="ml-2 text-[#f2f3f5]">auth.py:42</span>
                  </div>
                  <span className="text-[11px] text-[#90949c]">3/3 gates</span>
                </div>
                <div className="flex items-center justify-between gap-4 rounded-[4px] border border-hairline bg-[#17181a] p-3">
                  <div>
                    <span className="font-medium text-[#f87171]">
                      DROP [unknown file]
                    </span>
                    <span className="ml-2 text-[#90949c]">ghost.py:1</span>
                  </div>
                  <span className="text-[11px] text-[#90949c]">failed File</span>
                </div>
                <div className="flex items-center justify-between gap-4 rounded-[4px] border border-hairline bg-[#17181a] p-3">
                  <div>
                    <span className="font-medium text-[#f87171]">
                      DROP [ungrounded evidence]
                    </span>
                    <span className="ml-2 text-[#90949c]">auth.py:200</span>
                  </div>
                  <span className="text-[11px] text-[#90949c]">
                    failed Evidence
                  </span>
                </div>
              </div>
            </TerminalWindow>
          </div>
        </div>
      </section>

      {/* 5. Bottom CTA Band (#0f0f0f) */}
      <section className="bg-[#0f0f0f] py-24 lg:py-28">
        <div className="mx-auto max-w-7xl px-6 lg:px-20">
          <div className="max-w-4xl">
            <h2
              aria-label="$ ready to review a pull request?"
              className="font-headline mb-8 min-h-[2.1em] text-4xl leading-[1.05] text-[#f2f3f5] sm:min-h-[1.05em] sm:text-5xl lg:text-[56px]"
            >
              <span aria-hidden="true">$ ready to </span>
              <TypewriterPrompt phrases={CTA_PHRASES} />
            </h2>
            <button
              className="font-label inline-block cursor-pointer rounded-[4px] bg-[#dafa9c] px-6 py-3 text-sm font-medium text-[#0f0f0f] transition-all duration-150 hover:bg-[#c8ec84] active:scale-95"
              onClick={() => onNavigate("/review")}
              type="button"
            >
              Review a PR
            </button>
          </div>
        </div>
      </section>

      {/* Minimal Footer */}
      <footer
        className="w-full border-t border-hairline bg-[#0f0f0f] py-8"
        id="faq"
      >
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-4 px-6 md:flex-row lg:px-20">
          <div className="flex flex-wrap items-center gap-6">
            <a
              className="font-label text-sm font-medium text-[#f2f3f5]"
              href="/"
              onClick={(e) => {
                e.preventDefault();
                onNavigate("/");
              }}
            >
              &gt; pr-intelligence
            </a>
            {(["product", "protocol", "safety", "faq"] as const).map((id) => (
              <a
                key={id}
                className="font-label text-xs text-[#90949c] transition-colors duration-150 hover:text-[#f2f3f5]"
                href={`/#${id}`}
                onClick={(e) => {
                  e.preventDefault();
                  onNavigate("/", id);
                }}
              >
                {id}
              </a>
            ))}
          </div>
          <p className="font-label text-xs text-[#90949c]">
            Read-only automated review system · 2026
          </p>
        </div>
      </footer>
    </main>
  );
}
