import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { ApiClient } from "../api/client";
import { ApiError, type LeadFields, type LeadState } from "../api/types";
import { FIELD_ERRORS } from "../validation";
import { loadChat, saveChat, type StoredMessage } from "../storage";

export interface ChatError {
  kind: ApiError["kind"];
  message: string;
  retryable: boolean;
}

export interface LeadResult {
  ok: boolean;
  fieldErrors: Record<string, string>;
  formError: string | null;
}

export interface UseChatOptions {
  client: ApiClient;
  sourcePage?: string;
  supportEmail?: string;
}

let counter = 0;
const nextId = () => `m${Date.now().toString(36)}${(counter++).toString(36)}`;

export function useChat({ client, sourcePage, supportEmail }: UseChatOptions) {
  const initial = useMemo(loadChat, []);
  const [messages, setMessages] = useState<StoredMessage[]>(initial.messages);
  const [leadState, setLeadState] = useState<LeadState | null>(initial.leadState);
  const [sending, setSending] = useState(false);
  const [leadSending, setLeadSending] = useState(false);
  const [error, setError] = useState<ChatError | null>(null);
  const [blockedUntil, setBlockedUntil] = useState(0);
  const [now, setNow] = useState(() => Date.now());

  const tokenRef = useRef<string | null>(initial.token);
  const inflight = useRef(false); // synchronous guard: state updates are too late for double clicks
  const leadInflight = useRef(false);
  const lastFailed = useRef<string | null>(null);

  useEffect(() => {
    saveChat({ token: tokenRef.current, messages, leadState });
  }, [messages, leadState]);

  // Tick once a second only while rate-limited, to drive the countdown.
  useEffect(() => {
    if (blockedUntil <= Date.now()) return;
    const id = setInterval(() => {
      const t = Date.now();
      setNow(t);
      if (t >= blockedUntil) clearInterval(id);
    }, 1000);
    return () => clearInterval(id);
  }, [blockedUntil]);

  const secondsBlocked = blockedUntil > now ? Math.ceil((blockedUntil - now) / 1000) : 0;

  const newSession = useCallback(async (): Promise<string> => {
    const res = await client.createSession(sourcePage);
    tokenRef.current = res.session_token;
    setLeadState(null);
    return res.session_token;
  }, [client, sourcePage]);

  // Runs a call with the current session; if the backend says the session is
  // unknown or expired, silently starts a new one and retries once.
  const withSession = useCallback(
    async <T,>(fn: (token: string) => Promise<T>): Promise<T> => {
      let token = tokenRef.current ?? (await newSession());
      try {
        return await fn(token);
      } catch (e) {
        if (e instanceof ApiError && e.kind === "session_expired") {
          token = await newSession();
          return await fn(token);
        }
        throw e;
      }
    },
    [newSession],
  );

  const describe = useCallback(
    (e: unknown): ChatError => toChatError(e, supportEmail),
    [supportEmail],
  );

  const deliver = useCallback(
    async (text: string, addUserMessage: boolean) => {
      if (inflight.current) return;
      inflight.current = true;
      setSending(true);
      setError(null);
      if (addUserMessage) {
        setMessages((m) => [...m, { id: nextId(), role: "user", text, ts: Date.now() }]);
      }
      try {
        const res = await withSession((t) => client.sendMessage(t, text, sourcePage));
        lastFailed.current = null;
        setLeadState(res.lead_state);
        setMessages((m) => [
          ...m,
          { id: nextId(), role: "assistant", text: res.reply, ts: Date.now() },
        ]);
      } catch (e) {
        lastFailed.current = text;
        if (e instanceof ApiError && e.kind === "rate_limit") {
          const until = Date.now() + (e.retryAfter ?? 30) * 1000;
          setBlockedUntil(until);
          setNow(Date.now());
        }
        setError(describe(e));
      } finally {
        inflight.current = false;
        setSending(false);
      }
    },
    [client, describe, sourcePage, withSession],
  );

  const send = useCallback(
    (raw: string) => {
      const text = raw.trim();
      if (!text || Date.now() < blockedUntil) return;
      void deliver(text, true);
    },
    [blockedUntil, deliver],
  );

  const retry = useCallback(() => {
    if (lastFailed.current && Date.now() >= blockedUntil) void deliver(lastFailed.current, false);
  }, [blockedUntil, deliver]);

  const dismissError = useCallback(() => setError(null), []);

  const submitLead = useCallback(
    async (fields: LeadFields): Promise<LeadResult> => {
      if (leadInflight.current) return { ok: false, fieldErrors: {}, formError: null };
      leadInflight.current = true;
      setLeadSending(true);
      try {
        const res = await withSession((t) => client.captureLead(t, fields));
        setLeadState(res.lead_state);
        if (res.message) {
          setMessages((m) => [
            ...m,
            { id: nextId(), role: "assistant", text: res.message as string, ts: Date.now() },
          ]);
        }
        return { ok: true, fieldErrors: {}, formError: null };
      } catch (e) {
        if (e instanceof ApiError && e.kind === "validation") {
          const fieldErrors: Record<string, string> = {};
          for (const f of e.fields) if (FIELD_ERRORS[f]) fieldErrors[f] = FIELD_ERRORS[f];
          return {
            ok: false,
            fieldErrors,
            formError: Object.keys(fieldErrors).length
              ? null
              : "We couldn't save those details. Check them and try again.",
          };
        }
        return { ok: false, fieldErrors: {}, formError: describe(e).message };
      } finally {
        leadInflight.current = false;
        setLeadSending(false);
      }
    },
    [client, describe, withSession],
  );

  return {
    messages,
    leadState,
    sending,
    leadSending,
    error,
    secondsBlocked,
    send,
    retry,
    dismissError,
    submitLead,
  };
}

function toChatError(e: unknown, supportEmail?: string): ChatError {
  const contact = supportEmail ? ` or email ${supportEmail}` : "";
  const kind = e instanceof ApiError ? e.kind : "server";
  switch (kind) {
    case "network":
      return {
        kind,
        message: "Can't reach the assistant. Check your connection and try again.",
        retryable: true,
      };
    case "timeout":
      return {
        kind,
        message: "The assistant is taking too long to answer. Try again.",
        retryable: true,
      };
    case "rate_limit":
      return {
        kind,
        message: "You're sending messages quickly. Wait a moment, then try again.",
        retryable: true,
      };
    case "too_large":
    case "validation":
      return {
        kind,
        message: "That message couldn't be sent. Try a shorter one.",
        retryable: false,
      };
    default:
      return {
        kind: "server",
        message: `Something went wrong on our side. Try again${contact}.`,
        retryable: true,
      };
  }
}
