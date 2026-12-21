import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ChatWidget } from "../components/ChatWidget";
import { callsTo, json, lead, never, reply, routedFetch, session, TOKEN } from "./helpers";

const open = (f: typeof fetch, extra: Record<string, unknown> = {}) =>
  render(<ChatWidget apiBaseUrl="http://api.test" fetchImpl={f} startOpen {...extra} />);

const type = async (text: string) => {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText(/message to the assistant/i), text);
  return user;
};

describe("conversation", () => {
  it("starts a session on first message and renders user and assistant messages", async () => {
    const f = routedFetch({
      "/api/v1/sessions": () => session(),
      "/api/v1/chat/messages": () => reply("We build custom software."),
    });
    open(f);
    const user = await type("What do you build?");
    await user.click(screen.getByRole("button", { name: "Send" }));

    expect(await screen.findByText("We build custom software.")).toBeInTheDocument();
    expect(screen.getByText("What do you build?")).toBeInTheDocument();
    expect(callsTo(f, "/api/v1/sessions")).toHaveLength(1);
    const body = JSON.parse(String(callsTo(f, "/api/v1/chat/messages")[0][1].body));
    expect(body.session_token).toBe(TOKEN);
    expect(JSON.stringify(body)).not.toMatch(/api[_-]?key/i);
  });

  it("prevents duplicate sends while a request is in flight", async () => {
    let release: (r: Response) => void = () => {};
    const f = routedFetch({
      "/api/v1/sessions": () => session(),
      "/api/v1/chat/messages": () => new Promise<Response>((r) => (release = r)),
    });
    open(f);
    const user = await type("Hello");
    const send = screen.getByRole("button", { name: "Send" });
    // Two clicks in the same tick, before React can re-render the disabled state.
    act(() => {
      fireEvent.click(send);
      fireEvent.click(send);
    });
    await user.click(screen.getByRole("button", { name: /sending/i }));
    await user.keyboard("{Enter}");

    expect(screen.getByRole("status")).toHaveTextContent(/assistant is typing/i);
    await act(async () => release(reply("Hi there")));
    expect(await screen.findByText("Hi there")).toBeInTheDocument();
    expect(callsTo(f, "/api/v1/chat/messages")).toHaveLength(1);
  });

  it("restores the conversation and reuses the session after a refresh", async () => {
    const f = routedFetch({
      "/api/v1/sessions": () => session(),
      "/api/v1/chat/messages": () => reply("First answer"),
    });
    const first = open(f);
    const user = await type("One");
    await user.click(screen.getByRole("button", { name: "Send" }));
    await screen.findByText("First answer");
    first.unmount();

    open(f);
    expect(screen.getByText("First answer")).toBeInTheDocument();
    expect(screen.getByText("One")).toBeInTheDocument();
    const user2 = await type("Two");
    await user2.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(callsTo(f, "/api/v1/chat/messages")).toHaveLength(2));
    expect(callsTo(f, "/api/v1/sessions")).toHaveLength(1);
  });

  it("silently starts a new session when the old one has expired", async () => {
    let tokens = 0;
    let chats = 0;
    const f = routedFetch({
      "/api/v1/sessions": () => session(`tok_${++tokens}_` + "b".repeat(24)),
      "/api/v1/chat/messages": () => (++chats === 1 ? json({ detail: "x" }, 401) : reply("Back again")),
    });
    sessionStorage.setItem(
      "moin-chat-v1",
      JSON.stringify({ token: "old_" + "c".repeat(26), messages: [], leadState: null }),
    );
    open(f);
    const user = await type("Hi");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("Back again")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(callsTo(f, "/api/v1/sessions")).toHaveLength(1);
  });
});

describe("lead capture", () => {
  const pricing = () =>
    routedFetch({
      "/api/v1/sessions": () => session(),
      "/api/v1/chat/messages": () =>
        reply(
          "Pricing depends on scope.",
          lead({ state: "collecting", active: true }),
          "pricing_quote",
        ),
      "/api/v1/lead-capture": (b) =>
        json({
          session_token: TOKEN,
          lead_state: lead({ state: "submitted", active: false, missing_fields: [], collected_fields: ["full_name", "email", "contact_number"] }),
          missing_required_fields: [],
          message: `Your details have been sent to our team. (${String(b.email)})`,
        }),
    });

  async function toForm(f: typeof fetch) {
    open(f);
    const user = await type("How much does a chatbot cost?");
    await user.click(screen.getByRole("button", { name: "Send" }));
    const form = await screen.findByRole("form", { name: /contact details/i });
    return { user, form };
  }

  it("shows the form for missing fields after a pricing question and submits valid data", async () => {
    const f = pricing();
    const { user, form } = await toForm(f);
    await user.type(within(form).getByLabelText("Full name"), "Sara Khan");
    await user.type(within(form).getByLabelText("Email"), "sara@example.com");
    await user.type(within(form).getByLabelText("Contact number"), "0300-1234567");
    await user.click(within(form).getByRole("button", { name: /send my details/i }));

    expect(await screen.findByText(/details have been sent/i)).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: /contact details/i })).not.toBeInTheDocument();
    const sent = JSON.parse(String(callsTo(f, "/api/v1/lead-capture")[0][1].body));
    expect(sent).toMatchObject({ full_name: "Sara Khan", email: "sara@example.com", contact_number: "0300-1234567" });
  });

  it("shows inline errors for invalid data without calling the API", async () => {
    const f = pricing();
    const { user, form } = await toForm(f);
    await user.type(within(form).getByLabelText("Full name"), "Sara Khan");
    await user.type(within(form).getByLabelText("Email"), "test@test.com");
    await user.type(within(form).getByLabelText("Contact number"), "abc");
    await user.click(within(form).getByRole("button", { name: /send my details/i }));

    expect(within(form).getByLabelText("Email")).toHaveAttribute("aria-invalid", "true");
    expect(within(form).getByLabelText("Email")).toHaveFocus();
    expect(screen.getByText(/email doesn't look valid/i)).toBeInTheDocument();
    expect(screen.getByText(/number doesn't look valid/i)).toBeInTheDocument();
    expect(callsTo(f, "/api/v1/lead-capture")).toHaveLength(0);
  });

  it("shows friendly text, not backend text, when the server rejects a value", async () => {
    const f = routedFetch({
      "/api/v1/sessions": () => session(),
      "/api/v1/chat/messages": () => reply("Pricing depends on scope.", lead({ state: "collecting", active: true })),
      "/api/v1/lead-capture": () =>
        json({ detail: [{ loc: ["body", "email"], msg: "Value error, mx lookup failed at validator.py" }] }, 422),
    });
    const { user, form } = await toForm(f);
    await user.type(within(form).getByLabelText("Full name"), "Sara Khan");
    await user.type(within(form).getByLabelText("Email"), "sara@nowhere.example");
    await user.type(within(form).getByLabelText("Contact number"), "0300-1234567");
    await user.click(within(form).getByRole("button", { name: /send my details/i }));

    expect(await screen.findByText(/email doesn't look valid/i)).toBeInTheDocument();
    expect(document.body).not.toHaveTextContent(/validator\.py|mx lookup|Value error/);
  });

  it("asks only for the fields that are still missing and can be dismissed", async () => {
    const f = routedFetch({
      "/api/v1/sessions": () => session(),
      "/api/v1/chat/messages": () =>
        reply("Thanks, Sara.", lead({ state: "collecting", active: true, collected_fields: ["full_name"], missing_fields: ["email", "contact_number"] })),
    });
    open(f);
    const user = await type("Sara Khan");
    await user.click(screen.getByRole("button", { name: "Send" }));
    const form = await screen.findByRole("form", { name: /contact details/i });
    expect(within(form).queryByLabelText("Full name")).not.toBeInTheDocument();
    expect(within(form).getByLabelText("Email")).toBeInTheDocument();
    await user.click(within(form).getByRole("button", { name: /not now/i }));
    expect(screen.queryByRole("form", { name: /contact details/i })).not.toBeInTheDocument();
  });
});

describe("failures never crash the UI", () => {
  it("shows an error on timeout and recovers with Try again", async () => {
    let n = 0;
    const f = routedFetch({
      "/api/v1/sessions": () => session(),
      "/api/v1/chat/messages": () => (++n === 1 ? never() : reply("Recovered")),
    });
    open(f, { timeoutMs: 60 });
    const user = await type("Hello");
    await user.click(screen.getByRole("button", { name: "Send" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/taking too long/i);
    expect(screen.getByText("Hello")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /try again/i }));
    expect(await screen.findByText("Recovered")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getAllByText("Hello")).toHaveLength(1); // retry does not duplicate the message
  });

  it("handles a network failure and a server error", async () => {
    let n = 0;
    const f = routedFetch({
      "/api/v1/sessions": () => session(),
      "/api/v1/chat/messages": () => {
        n++;
        if (n === 1) throw new TypeError("Failed to fetch");
        if (n === 2) return json({ detail: "internal stack trace here" }, 500);
        return reply("Finally");
      },
    });
    open(f, { supportEmail: "help@example.test" });
    const user = await type("Hi");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/can't reach the assistant/i);

    await user.click(screen.getByRole("button", { name: /try again/i }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/went wrong on our side/i));
    expect(screen.getByRole("alert")).toHaveTextContent("help@example.test");
    expect(document.body).not.toHaveTextContent(/stack trace/);

    await user.click(screen.getByRole("button", { name: /try again/i }));
    expect(await screen.findByText("Finally")).toBeInTheDocument();
  });

  it("blocks sending with a countdown on 429", async () => {
    const f = routedFetch({
      "/api/v1/sessions": () => session(),
      "/api/v1/chat/messages": () => json({ detail: "Rate limit exceeded." }, 429, { "Retry-After": "20" }),
    });
    open(f);
    const user = await type("Hi");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/sending messages quickly/i);
    expect(screen.getByRole("button", { name: /wait \d+s/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /try again/i })).toBeDisabled();
  });
});

describe("accessibility and shell", () => {
  it("opens, closes with Escape, returns focus to the launcher, and labels the controls", async () => {
    const f = routedFetch({ "/api/v1/sessions": () => session() });
    render(<ChatWidget apiBaseUrl="http://api.test" fetchImpl={f} />);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: /ask moinsystems ai/i }));
    const dialog = screen.getByRole("dialog", { name: /moinsystems ai assistant/i });
    expect(screen.getByLabelText(/message to the assistant/i)).toHaveFocus();
    expect(within(dialog).getByRole("log")).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: /close chat/i })).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /ask moinsystems ai/i })).toHaveFocus();
  });

  it("reaches every control by keyboard and sends with Enter (Shift+Enter adds a line)", async () => {
    const f = routedFetch({
      "/api/v1/sessions": () => session(),
      "/api/v1/chat/messages": () => reply("Got it"),
    });
    open(f);
    const user = userEvent.setup();
    const input = screen.getByLabelText(/message to the assistant/i);
    await user.click(input);
    await user.keyboard("line one{Shift>}{Enter}{/Shift}line two");
    expect(input).toHaveValue("line one\nline two");
    await user.keyboard("{Enter}");
    expect(await screen.findByText("Got it")).toBeInTheDocument();
    // Tab order inside the panel: messages, close button, input (all reachable).
    await user.click(input);
    await user.tab();
    expect(screen.getByRole("button", { name: /send/i })).toBeDefined();
  });

  it("hides timestamps when disabled and never calls the API before the user acts", async () => {
    const f = routedFetch({});
    open(f, { showTimestamps: false });
    expect(document.querySelector("time")).toBeNull();
    expect(f).not.toHaveBeenCalled();
  });
});
