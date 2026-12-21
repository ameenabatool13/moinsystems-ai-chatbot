import { vi } from "vitest";
import type { LeadState } from "../api/types";

export const TOKEN = "tok_" + "a".repeat(30);

export const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });

export const lead = (over: Partial<LeadState> = {}): LeadState => ({
  state: "idle",
  collected_fields: [],
  active: false,
  missing_fields: ["full_name", "email", "contact_number"],
  ...over,
});

export const session = (token = TOKEN) => json({ session_token: token, expires_in_hours: 24 });

export const reply = (text: string, leadState: LeadState = lead(), intent = "normal_query") =>
  json({ reply: text, session_token: TOKEN, intent, lead_state: leadState, request_id: "req-1" });

type Handler = (body: Record<string, unknown>) => Response | Promise<Response>;

/** Fake fetch routed by URL path. Honors AbortSignal like the real one. */
export function routedFetch(routes: Record<string, Handler>) {
  return vi.fn((url: RequestInfo | URL, init?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    const handler = routes[path];
    if (!handler) return Promise.resolve(json({ detail: "not found" }, 404));
    const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {};
    return new Promise<Response>((resolve, reject) => {
      init?.signal?.addEventListener("abort", () =>
        reject(new DOMException("aborted", "AbortError")),
      );
      Promise.resolve(handler(body)).then(resolve, reject);
    });
  }) as unknown as typeof fetch & ReturnType<typeof vi.fn>;
}

export const never = () => new Promise<Response>(() => {});
export const callsTo = (f: ReturnType<typeof vi.fn>, path: string) =>
  f.mock.calls.filter((c) => String(c[0]).endsWith(path));
