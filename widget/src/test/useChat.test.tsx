import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ApiClient } from "../api/client";
import { useChat } from "../hooks/useChat";
import { callsTo, reply, routedFetch, session } from "./helpers";

describe("useChat guards", () => {
  it("sends only once when send() is called twice in the same tick", async () => {
    let release: (r: Response) => void = () => {};
    const f = routedFetch({
      "/api/v1/sessions": () => session(),
      "/api/v1/chat/messages": () => new Promise<Response>((r) => (release = r)),
    });
    const client = new ApiClient({ baseUrl: "http://api.test", fetchImpl: f });
    const { result } = renderHook(() => useChat({ client }));

    act(() => {
      result.current.send("same message");
      result.current.send("same message");
    });
    await waitFor(() => expect(callsTo(f, "/api/v1/chat/messages")).toHaveLength(1));
    await act(async () => release(reply("ok")));
    await waitFor(() => expect(result.current.sending).toBe(false));

    expect(callsTo(f, "/api/v1/chat/messages")).toHaveLength(1);
    expect(result.current.messages.filter((m) => m.role === "user")).toHaveLength(1);
  });
});
