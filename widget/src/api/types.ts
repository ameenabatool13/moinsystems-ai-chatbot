// Mirrors the FastAPI contract (app/schemas). The widget only consumes it.

export type Intent =
  | "normal_query"
  | "service_inquiry"
  | "pricing_quote"
  | "high_buying_intent"
  | "fallback";

export type LeadStateName =
  | "idle"
  | "collecting"
  | "ready"
  | "submitted"
  | "failed_retryable";

export type RequiredLeadField = "full_name" | "email" | "contact_number";

export interface LeadState {
  state: LeadStateName;
  collected_fields: string[];
  active: boolean;
  missing_fields: string[];
}

export interface SessionResponse {
  session_token: string;
  expires_in_hours: number;
}

export interface ChatResponse {
  reply: string;
  session_token: string;
  intent: Intent;
  lead_state: LeadState;
  request_id: string;
}

export interface LeadFields {
  full_name?: string;
  email?: string;
  contact_number?: string;
  company_name?: string;
  project_summary?: string;
}

export interface LeadCaptureResponse {
  session_token: string;
  lead_state: LeadState;
  missing_required_fields: string[];
  message: string | null;
}

export type ApiErrorKind =
  | "network"
  | "timeout"
  | "rate_limit"
  | "session_expired"
  | "validation"
  | "too_large"
  | "server";

export class ApiError extends Error {
  readonly kind: ApiErrorKind;
  readonly status: number | null;
  /** Seconds to wait before retrying (rate limits). */
  readonly retryAfter: number | null;
  /** Field names the backend rejected (validation). Messages are never exposed. */
  readonly fields: string[];

  constructor(
    kind: ApiErrorKind,
    opts: { status?: number | null; retryAfter?: number | null; fields?: string[] } = {},
  ) {
    super(kind);
    this.name = "ApiError";
    this.kind = kind;
    this.status = opts.status ?? null;
    this.retryAfter = opts.retryAfter ?? null;
    this.fields = opts.fields ?? [];
  }
}
