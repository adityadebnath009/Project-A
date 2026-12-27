import type { ReviewReport } from "../types/report";

const ALLOWED_HOSTS = new Set(["github.com", "www.github.com"]);
const PR_PATH_RE = /^\/([^/]+)\/([^/]+)\/pull\/(\d+)(?:\/.*)?$/;

export interface ParsedPRUrl {
  owner: string;
  repo: string;
  prNumber: number;
  normalizedUrl: string;
}

export class ReviewApiError extends Error {
  status?: number;

  constructor(message: string, status?: number) {
    super(message);
    this.name = "ReviewApiError";
    this.status = status;
  }
}

/**
 * Mirrors src/pr_intelligence/orchestrator/parser.py for instant inline feedback.
 */
export function validatePrUrl(
  rawUrl: string
): { ok: true; value: ParsedPRUrl } | { ok: false; error: string } {
  const trimmed = rawUrl.trim();
  if (!trimmed) {
    return { ok: false, error: "PR URL cannot be empty." };
  }

  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    return {
      ok: false,
      error: "URL must match https://github.com/<owner>/<repo>/pull/<number>.",
    };
  }

  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    return { ok: false, error: "PR URL must use http or https." };
  }

  const host = parsed.hostname.toLowerCase();
  if (!ALLOWED_HOSTS.has(host)) {
    return {
      ok: false,
      error: "Only github.com pull request URLs are supported.",
    };
  }

  const match = PR_PATH_RE.exec(parsed.pathname);
  if (!match) {
    return {
      ok: false,
      error: "URL must match https://github.com/<owner>/<repo>/pull/<number>.",
    };
  }

  const owner = match[1];
  const repo = match[2].replace(/\.git$/, "");
  const prNumber = Number(match[3]);

  if (!owner || !repo || owner.includes("..") || repo.includes("..")) {
    return {
      ok: false,
      error: "Invalid owner or repository name in PR URL.",
    };
  }

  if (!Number.isInteger(prNumber) || prNumber <= 0) {
    return { ok: false, error: "Pull request number must be positive." };
  }

  return {
    ok: true,
    value: {
      owner,
      repo,
      prNumber,
      normalizedUrl: `https://github.com/${owner}/${repo}/pull/${prNumber}`,
    },
  };
}

export async function runReview(
  prUrl: string,
  signal?: AbortSignal
): Promise<ReviewReport> {
  let response: Response;
  try {
    response = await fetch("/api/review", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ pr_url: prUrl.trim() }),
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new ReviewApiError(
      "Could not reach the Orchestrator API at /api/review. Make sure the backend is running on http://127.0.0.1:8000."
    );
  }

  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }

  if (!response.ok) {
    const detail =
      body &&
      typeof body === "object" &&
      "detail" in body &&
      typeof (body as { detail?: unknown }).detail === "string"
        ? (body as { detail: string }).detail
        : `Request failed with HTTP ${response.status}.`;
    throw new ReviewApiError(detail, response.status);
  }

  return body as ReviewReport;
}
