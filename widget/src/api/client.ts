import {
  ApiError,
  type ChatResponse,
  type LeadCaptureResponse,
  type LeadFields,
  type SessionResponse,
} from "./types";

export interface ClientOptions {
  baseUrl: string;
  /** Per-request timeout in ms. */
  timeoutMs?: number;
  fetchImpl?: typeof fetch;
}

const DEFAULT_TIMEOUT_MS = 25_000;
const DEFAULT_RETRY_AFTER_S = 30;

export class ApiClient {
  private readonly baseUrl: string;
  private readonly timeoutMs: number;
  private readonly fetchImpl: typeof fetch;

  constructor(opts: ClientOptions) {
    this.baseUrl = opts.baseUrl.replace(/\/+$/, "");
    this.timeoutMs = opts.timeoutMs ?? DEFAULT_TIMEOUT_MS;
    this.fetchImpl = opts.fetchImpl ?? ((...a) => fetch(...a));
  }

  createSession(sourcePage?: string): Promise<SessionResponse> {
    return this.post<SessionResponse>("/api/v1/sessions", {
      source_page: sourcePage ?? null,
    });
  }

  sendMessage(
    sessionToken: string,
    message: string,
    sourcePage?: string,
  ): Promise<ChatResponse> {
    return this.post<ChatResponse>("/api/v1/chat/messages", {
      session_token: sessionToken,
      message,
      source_page: sourcePage ?? null,
    });
  }

  captureLead(sessionToken: string, fields: LeadFields): Promise<LeadCaptureResponse> {
    return this.post<LeadCaptureResponse>("/api/v1/lead-capture", {
      session_token: sessionToken,
      ...fields,
    });
  }

  private async post<T>(path: string, body: unknown): Promise<T> {
    const controller = new AbortController();
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, this.timeoutMs);

    let res: Response;
    try {
      res = await this.fetchImpl(`${this.baseUrl}${path}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: controller.signal,
      });
    } catch {
      throw new ApiError(timedOut ? "timeout" : "network");
    } finally {
      clearTimeout(timer);
    }

    if (res.ok) {
      try {
        return (await res.json()) as T;
      } catch {
        throw new ApiError("server", { status: res.status });
      }
    }
    throw await toApiError(res);
  }
}

async function toApiError(res: Response): Promise<ApiError> {
  const status = res.status;
  if (status === 401) return new ApiError("session_expired", { status });
  if (status === 413) return new ApiError("too_large", { status });
  if (status === 429) {
    const header = Number(res.headers.get("Retry-After"));
    const retryAfter = Number.isFinite(header) && header > 0 ? header : DEFAULT_RETRY_AFTER_S;
    return new ApiError("rate_limit", { status, retryAfter });
  }
  if (status === 422 || status === 400) {
    return new ApiError("validation", { status, fields: await rejectedFields(res) });
  }
  return new ApiError("server", { status });
}

/** Reads only WHICH fields failed from the 422 body. Backend messages are discarded. */
async function rejectedFields(res: Response): Promise<string[]> {
  try {
    const data = (await res.json()) as { detail?: unknown };
    if (!Array.isArray(data.detail)) return [];
    const fields = data.detail
      .map((d: { loc?: unknown[] }) => (Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : null))
      .filter((f): f is string => typeof f === "string");
    return [...new Set(fields)];
  } catch {
    return [];
  }
}
