import { describe, expect, it } from "vitest";
import { ApiClient } from "../api/client";
import { ApiError } from "../api/types";
import { json, never, routedFetch, session, TOKEN } from "./helpers";

const client = (f: typeof fetch, timeoutMs = 5000) =>
  new ApiClient({ baseUrl: "http://api.test/", fetchImpl: f, timeoutMs });

async function kind(p: Promise<unknown>) {
  try {
    await p;
  } catch (e) {
    return e as ApiError;
  }
  throw new Error("expected rejection");
}

describe("ApiClient", () => {
  it("creates a session and strips the trailing slash from the base URL", async () => {
    const f = routedFetch({ "/api/v1/sessions": () => session() });
    const res = await client(f).createSession("https://site.test/page");
    expect(res.session_token).toBe(TOKEN);
    expect(String((f as unknown as { mock: { calls: unknown[][] } }).mock.calls[0][0])).toBe(
      "http://api.test/api/v1/sessions",
    );
  });

  it("maps a timeout", async () => {
    const f = routedFetch({ "/api/v1/sessions": never });
    expect((await kind(client(f, 30).createSession())).kind).toBe("timeout");
  });

  it("maps a network failure", async () => {
    const f = (() => Promise.reject(new TypeError("Failed to fetch"))) as unknown as typeof fetch;
    expect((await kind(client(f).createSession())).kind).toBe("network");
  });

  it("maps 401 to session_expired and 413 to too_large", async () => {
    const a = routedFetch({ "/api/v1/chat/messages": () => json({ detail: "x" }, 401) });
    expect((await kind(client(a).sendMessage(TOKEN, "hi"))).kind).toBe("session_expired");
    const b = routedFetch({ "/api/v1/chat/messages": () => json({ detail: "x" }, 413) });
    expect((await kind(client(b).sendMessage(TOKEN, "hi"))).kind).toBe("too_large");
  });

  it("reads Retry-After on 429 and falls back to 30s when the header is hidden", async () => {
    const a = routedFetch({ "/api/v1/chat/messages": () => json({ detail: "x" }, 429, { "Retry-After": "12" }) });
    expect((await kind(client(a).sendMessage(TOKEN, "hi"))).retryAfter).toBe(12);
    const b = routedFetch({ "/api/v1/chat/messages": () => json({ detail: "x" }, 429) });
    expect((await kind(client(b).sendMessage(TOKEN, "hi"))).retryAfter).toBe(30);
  });

  it("keeps only the rejected field names from a 422, never the backend message", async () => {
    const f = routedFetch({
      "/api/v1/lead-capture": () =>
        json({ detail: [{ loc: ["body", "email"], msg: "Value error, invalid email" }] }, 422),
    });
    const err = await kind(client(f).captureLead(TOKEN, { email: "x" }));
    expect(err.kind).toBe("validation");
    expect(err.fields).toEqual(["email"]);
    expect(JSON.stringify(err)).not.toContain("Value error");
  });

  it("maps 5xx to server", async () => {
    const f = routedFetch({ "/api/v1/chat/messages": () => json({ detail: "boom" }, 503) });
    expect((await kind(client(f).sendMessage(TOKEN, "hi"))).kind).toBe("server");
  });
});
