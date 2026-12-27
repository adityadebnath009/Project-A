import { useEffect, useRef, useState } from "react";
import { AlertCircle, RotateCcw } from "lucide-react";
import { TerminalWindow } from "../components/TerminalWindow";
import { ReviewResults } from "../components/ReviewResults";
import { ReviewApiError, runReview, validatePrUrl } from "../lib/api";
import type { ReviewReport } from "../types/report";

const EXAMPLE_PRS = [
  {
    label: "pallets/flask#5660",
    url: "https://github.com/pallets/flask/pull/5660",
  },
  {
    label: "fastapi/fastapi#12000",
    url: "https://github.com/fastapi/fastapi/pull/12000",
  },
  {
    label: "encode/httpx#3100",
    url: "https://github.com/encode/httpx/pull/3100",
  },
] as const;

type ViewState = "ready" | "running" | "error" | "results";

interface ReviewPageProps {
  onResultsChange: (hasResults: boolean) => void;
  resetSignal: number;
}

export function ReviewPage({ onResultsChange, resetSignal }: ReviewPageProps) {
  const [urlInput, setUrlInput] = useState<string>("");
  const [validationError, setValidationError] = useState<string | null>(null);
  const [apiError, setApiError] = useState<{
    message: string;
    status?: number;
  } | null>(null);
  const [viewState, setViewState] = useState<ViewState>("ready");
  const [report, setReport] = useState<ReviewReport | null>(null);
  const [elapsedMs, setElapsedMs] = useState<number>(0);

  const inputRef = useRef<HTMLInputElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const prevResetSignal = useRef<number>(resetSignal);

  useEffect(() => {
    onResultsChange(viewState === "results" && report !== null);
  }, [viewState, report, onResultsChange]);

  useEffect(() => {
    if (resetSignal !== prevResetSignal.current) {
      prevResetSignal.current = resetSignal;
      abortRef.current?.abort();
      setReport(null);
      setApiError(null);
      setValidationError(null);
      setViewState("ready");
      setElapsedMs(0);
      window.scrollTo({ top: 0, behavior: "smooth" });
      window.setTimeout(() => inputRef.current?.focus(), 60);
    }
  }, [resetSignal]);

  useEffect(() => {
    if (viewState !== "running") return;
    const startedAt = Date.now();
    setElapsedMs(0);
    const id = window.setInterval(() => {
      setElapsedMs(Date.now() - startedAt);
    }, 100);
    return () => window.clearInterval(id);
  }, [viewState]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  async function executeReview(rawUrl: string) {
    const check = validatePrUrl(rawUrl);
    if (!check.ok) {
      setValidationError(check.error);
      setApiError(null);
      inputRef.current?.focus();
      return;
    }

    setValidationError(null);
    setApiError(null);
    setUrlInput(check.value.normalizedUrl);
    setViewState("running");

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const data = await runReview(check.value.normalizedUrl, controller.signal);
      setReport(data);
      setViewState("results");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        setViewState("ready");
        return;
      }
      if (err instanceof ReviewApiError) {
        setApiError({ message: err.message, status: err.status });
      } else {
        setApiError({
          message:
            err instanceof Error
              ? err.message
              : "Unexpected error while running the PR review.",
        });
      }
      setViewState("error");
    }
  }

  function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (viewState === "running") return;
    void executeReview(urlInput);
  }

  function handleCancel() {
    abortRef.current?.abort();
    setViewState("ready");
  }

  // Results state
  if (viewState === "results" && report) {
    return (
      <div className="flex min-h-screen flex-col bg-[#0f0f0f]">
        <main className="flex-1">
          <ReviewResults report={report} />
        </main>
        <footer className="w-full border-t border-hairline bg-[#0f0f0f] py-6">
          <div className="mx-auto max-w-[1280px] px-6 lg:px-20">
            <p className="font-label text-xs text-[#90949c]">
              {report.guidelines?.found
                ? "// read-only automated review. checks contribution guidelines from the base branch. does not run tests or check ci."
                : "// read-only automated review. does not run tests, check ci, or validate contribution guidelines."}
            </p>
          </div>
        </footer>
      </div>
    );
  }

  const isRunning = viewState === "running";
  const activeStep = elapsedMs < 2200 ? 0 : elapsedMs < 9000 ? 1 : 2;

  return (
    <div className="flex min-h-screen flex-col bg-[#0f0f0f]">
      <main className="mx-auto w-full max-w-7xl flex-1 px-6 pt-32 pb-20 lg:px-20">
        <div className="mx-auto max-w-[720px]">
          {/* Heading & Subline */}
          <div className="mb-10">
            <h1 className="font-headline mb-4 text-[44px] leading-[1.08] text-[#f2f3f5]">
              Review a pull request
            </h1>
            <p className="font-body text-[18px] leading-[1.6] text-[#90949c]">
              Enter any public GitHub pull request URL. Analysis runs read-only
              across Code Review, Security, and Guidelines agents.
            </p>
          </div>

          {/* Input Terminal Window Card */}
          <TerminalWindow
            ariaLabel="Pull request URL input"
            className="mb-5"
            headerBgClass="bg-[#17181a]"
            roundedClass="rounded-[12px]"
            rightSlot={
              isRunning ? (
                <span className="font-label text-xs text-[#dafa9c]">
                  {(elapsedMs / 1000).toFixed(1)}s
                </span>
              ) : (
                <span aria-hidden="true" className="w-[1px]" />
              )
            }
            title="pr-review — bash"
          >
            <form className="space-y-4 p-6" noValidate onSubmit={handleSubmit}>
              <div className="font-label flex items-center gap-2 text-sm">
                <span className="text-[#dafa9c]">$</span>
                <span className="text-[#90949c]">pr-review</span>
                {isRunning ? (
                  <span className="text-xs text-[#dafa9c]">(running…)</span>
                ) : null}
              </div>

              <div className="flex flex-col gap-3 sm:flex-row">
                <label className="sr-only" htmlFor="pr-url-input">
                  GitHub Pull Request URL
                </label>
                <input
                  ref={inputRef}
                  aria-describedby={
                    validationError ? "pr-url-error" : undefined
                  }
                  aria-invalid={Boolean(validationError)}
                  className="font-label h-12 flex-1 rounded-[8px] border border-hairline bg-[#0f0f0f] px-4 text-sm text-[#f2f3f5] transition-colors duration-150 placeholder:text-[#90949c]/60 focus:border-[#dafa9c] focus:outline-none disabled:cursor-not-allowed disabled:opacity-70"
                  disabled={isRunning}
                  id="pr-url-input"
                  onChange={(e) => {
                    setUrlInput(e.target.value);
                    if (validationError) setValidationError(null);
                    if (apiError) {
                      setApiError(null);
                      setViewState("ready");
                    }
                  }}
                  placeholder="https://github.com/pallets/flask/pull/5660"
                  type="url"
                  value={urlInput}
                />
                {isRunning ? (
                  <button
                    className="font-label h-12 shrink-0 cursor-pointer rounded-[8px] border border-hairline bg-[#1f2023] px-6 text-sm text-[#f2f3f5] transition-colors duration-150 hover:bg-[#2a2b30] active:scale-95"
                    onClick={handleCancel}
                    type="button"
                  >
                    Cancel
                  </button>
                ) : (
                  <button
                    className="font-label h-12 shrink-0 cursor-pointer rounded-[8px] bg-[#dafa9c] px-6 text-sm font-medium text-[#0f0f0f] transition-all duration-150 hover:bg-[#c8ec84] active:scale-95"
                    type="submit"
                  >
                    Run review
                  </button>
                )}
              </div>

              {validationError ? (
                <p
                  className="font-label text-xs text-[#f87171]"
                  id="pr-url-error"
                  role="alert"
                >
                  {validationError}
                </p>
              ) : null}
            </form>
          </TerminalWindow>

          {/* Error Banner */}
          {viewState === "error" && apiError ? (
            <div
              className="mb-6 flex flex-col justify-between gap-4 rounded-[8px] border border-hairline border-l-2 border-l-[#f87171] bg-[#17181a] p-4 sm:flex-row sm:items-center"
              role="alert"
            >
              <div className="flex items-start gap-3">
                <AlertCircle
                  aria-hidden="true"
                  className="mt-0.5 h-4 w-4 shrink-0 text-[#f87171]"
                />
                <div className="space-y-1">
                  <div className="font-label text-xs font-medium text-[#f87171]">
                    {apiError.status
                      ? `HTTP ${apiError.status} error`
                      : "Request failed"}
                  </div>
                  <p className="font-body text-sm leading-relaxed text-[#f2f3f5]">
                    {apiError.message}
                  </p>
                </div>
              </div>
              <button
                className="font-label inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-[4px] border border-hairline bg-[#0f0f0f] px-3 py-1.5 text-xs text-[#f2f3f5] transition-colors duration-150 hover:bg-[#1f2023]"
                onClick={() => void executeReview(urlInput)}
                type="button"
              >
                <RotateCcw aria-hidden="true" className="h-3.5 w-3.5" />
                Try again
              </button>
            </div>
          ) : null}

          {/* Example PR Chips */}
          <div
            aria-label="Example pull requests"
            className="mb-12 flex flex-wrap items-center gap-2.5"
          >
            <span className="font-label mr-1 text-xs text-[#90949c]">
              examples:
            </span>
            {EXAMPLE_PRS.map((example) => (
              <button
                key={example.url}
                className="font-label cursor-pointer rounded-[8px] border border-hairline bg-[#17181a] px-3 py-1.5 text-xs text-[#90949c] transition-colors duration-150 hover:bg-[#1f2023] hover:text-[#f2f3f5] disabled:cursor-not-allowed disabled:opacity-50"
                disabled={isRunning}
                onClick={() => {
                  setUrlInput(example.url);
                  setValidationError(null);
                  setApiError(null);
                  if (viewState === "error") setViewState("ready");
                  inputRef.current?.focus();
                }}
                type="button"
              >
                {example.label}
              </button>
            ))}
          </div>

          {/* 3-Column Hairline-Separated Technical Note Strip */}
          <div className="mb-10 grid grid-cols-1 divide-y divide-hairline rounded-[12px] border border-hairline bg-[#17181a] md:grid-cols-3 md:divide-x md:divide-y-0">
            <div className="p-4">
              <div className="font-label mb-1 text-[13px] text-[#f2f3f5]">
                Read-only GitHub MCP
              </div>
              <div className="font-body text-[13px] leading-relaxed text-[#90949c]">
                4 tools, credentials isolated server-side
              </div>
            </div>
            <div className="p-4">
              <div className="font-label mb-1 text-[13px] text-[#f2f3f5]">
                Concurrent A2A agents
              </div>
              <div className="font-body text-[13px] leading-relaxed text-[#90949c]">
                Code Review, Security, and Guidelines run in parallel
              </div>
            </div>
            <div className="p-4">
              <div className="font-label mb-1 text-[13px] text-[#f2f3f5]">
                Verified evidence
              </div>
              <div className="font-body text-[13px] leading-relaxed text-[#90949c]">
                Diff lines and base-branch rule quotes verified
              </div>
            </div>
          </div>

          {/* Orchestrator Trace Preview / Active Progress Card */}
          <TerminalWindow
            ariaLabel={isRunning ? "Review progress" : "In progress preview"}
            className="mb-10"
            headerBgClass="bg-[#17181a]"
            roundedClass="rounded-[12px]"
            rightSlot={
              isRunning ? (
                <span className="font-label text-xs text-[#dafa9c]">
                  active · {(elapsedMs / 1000).toFixed(1)}s
                </span>
              ) : (
                <span className="font-label text-[11px] text-[#90949c]">
                  preview
                </span>
              )
            }
            title="orchestrator — trace"
          >
            <div className="font-label space-y-3 p-5 text-xs">
              {[
                "Fetch PR metadata and diff once via MCP",
                "Discover specialists and run concurrent A2A reviews",
                "Verify, deduplicate, and assemble report",
              ].map((stepLabel, idx) => {
                if (!isRunning) {
                  const previewClass =
                    idx === 0
                      ? "text-[#4ade80]"
                      : idx === 1
                        ? "text-[#dafa9c]"
                        : "text-[#90949c]";
                  const previewSymbol = idx === 0 ? "✓" : idx === 1 ? "●" : "○";
                  return (
                    <div
                      key={stepLabel}
                      className={`flex items-center gap-3 ${previewClass}`}
                    >
                      <span>{previewSymbol}</span>
                      <span>{stepLabel}</span>
                    </div>
                  );
                }

                const isDone = idx < activeStep;
                const isCurrent = idx === activeStep;
                return (
                  <div
                    key={stepLabel}
                    className={`flex items-center gap-3 ${
                      isDone
                        ? "text-[#4ade80]"
                        : isCurrent
                          ? "text-[#dafa9c]"
                          : "text-[#90949c]"
                    }`}
                  >
                    <span className={isCurrent ? "dot-pulse" : undefined}>
                      {isDone ? "✓" : isCurrent ? "●" : "○"}
                    </span>
                    <span>{stepLabel}</span>
                  </div>
                );
              })}
            </div>
          </TerminalWindow>

          {/* Slim Bottom Monospace Disclaimer */}
          <p className="font-label text-xs text-[#90949c]">
            // read-only automated review. checks contribution guidelines from
            the base branch. does not run tests or check ci.
          </p>
        </div>
      </main>
    </div>
  );
}
