import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { ApiClient } from "../api/client";
import { useChat } from "../hooks/useChat";
import { Composer } from "./Composer";
import { LeadForm } from "./LeadForm";
import { MessageList } from "./MessageList";

export interface WidgetConfig {
  apiBaseUrl: string;
  title?: string;
  greeting?: string;
  showTimestamps?: boolean;
  /** Shown in error messages when set. Never hard-coded in the widget. */
  supportEmail?: string;
  sourcePage?: string;
  maxMessageChars?: number;
  timeoutMs?: number;
  /** Test hook. */
  fetchImpl?: typeof fetch;
  startOpen?: boolean;
}

const REQUIRED = ["full_name", "email", "contact_number"] as const;
type Required3 = (typeof REQUIRED)[number];

export function ChatWidget(config: WidgetConfig) {
  const {
    apiBaseUrl,
    title = "MoinSystems AI assistant",
    greeting = "Hi, I'm the MoinSystems AI assistant. Ask about our services, or tell me about your project.",
    showTimestamps = true,
    supportEmail,
    maxMessageChars = 2000,
    timeoutMs,
    fetchImpl,
    startOpen = false,
  } = config;
  const sourcePage =
    config.sourcePage ?? (typeof window !== "undefined" ? window.location.origin + window.location.pathname : undefined);

  const client = useMemo(
    () => new ApiClient({ baseUrl: apiBaseUrl, timeoutMs, fetchImpl }),
    [apiBaseUrl, timeoutMs, fetchImpl],
  );
  const chat = useChat({ client, sourcePage, supportEmail });

  const [open, setOpen] = useState(startOpen);
  const [leadDismissed, setLeadDismissed] = useState(false);
  const launcherRef = useRef<HTMLButtonElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const wasOpen = useRef(startOpen);

  useEffect(() => {
    if (open) inputRef.current?.focus();
    else if (wasOpen.current) launcherRef.current?.focus();
    wasOpen.current = open;
  }, [open]);

  const missing = (chat.leadState?.missing_fields ?? []).filter((f): f is Required3 =>
    (REQUIRED as readonly string[]).includes(f),
  );
  const showLead =
    !leadDismissed &&
    !!chat.leadState?.active &&
    chat.leadState.state !== "submitted" &&
    chat.leadState.state !== "failed_retryable" &&
    missing.length > 0;

  useEffect(() => {
    // A fresh capture flow (new session or retry) should show the form again.
    if (chat.leadState?.state === "idle") setLeadDismissed(false);
  }, [chat.leadState?.state]);

  const onKeyDown = (e: KeyboardEvent<HTMLElement>) => {
    if (e.key === "Escape") setOpen(false);
  };

  if (!open) {
    return (
      <div className="mc-root">
        <button
          ref={launcherRef}
          type="button"
          className="mc-launcher"
          aria-expanded={false}
          aria-controls="mc-panel"
          onClick={() => setOpen(true)}
        >
          <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M21 12a8 8 0 0 1-11.5 7.2L4 20l1-4.3A8 8 0 1 1 21 12Z" />
          </svg>
          <span>Ask MoinSystems AI</span>
        </button>
      </div>
    );
  }

  return (
    <div className="mc-root">
      <section
        id="mc-panel"
        className="mc-panel"
        role="dialog"
        aria-modal="false"
        aria-label={title}
        onKeyDown={onKeyDown}
      >
        <header className="mc-header">
          <h2 className="mc-title">{title}</h2>
          <button type="button" className="mc-close" aria-label="Close chat" onClick={() => setOpen(false)}>
            <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
              <path d="M6 6l12 12M18 6 6 18" />
            </svg>
          </button>
        </header>

        <MessageList
          messages={chat.messages}
          greeting={greeting}
          showTimestamps={showTimestamps}
          typing={chat.sending}
          leadForm={
            showLead ? (
              <LeadForm
                missing={missing}
                sending={chat.leadSending}
                onSubmit={chat.submitLead}
                onDismiss={() => setLeadDismissed(true)}
              />
            ) : undefined
          }
        />

        {chat.error && (
          <div className="mc-error" role="alert">
            <p>
              {chat.error.message}
              {chat.error.kind === "rate_limit" && chat.secondsBlocked > 0
                ? ` (${chat.secondsBlocked}s)`
                : ""}
            </p>
            <div className="mc-error-actions">
              {chat.error.retryable && (
                <button type="button" className="mc-primary" onClick={chat.retry} disabled={chat.sending || chat.secondsBlocked > 0}>
                  Try again
                </button>
              )}
              <button type="button" className="mc-quiet" onClick={chat.dismissError}>
                Dismiss
              </button>
            </div>
          </div>
        )}

        <Composer
          ref={inputRef}
          disabled={false}
          busy={chat.sending}
          blockedSeconds={chat.secondsBlocked}
          maxChars={maxMessageChars}
          onSend={chat.send}
        />
      </section>
    </div>
  );
}
