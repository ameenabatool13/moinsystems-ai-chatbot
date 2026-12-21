import { useEffect, useRef, type ReactNode } from "react";
import type { StoredMessage } from "../storage";

interface Props {
  messages: StoredMessage[];
  greeting: string;
  showTimestamps: boolean;
  typing: boolean;
  leadForm?: ReactNode;
}

const time = (ts: number) =>
  new Date(ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

export function MessageList({ messages, greeting, showTimestamps, typing, leadForm }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const hasLeadForm = leadForm !== undefined;

  useEffect(() => {
    const el = ref.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages.length, typing, hasLeadForm]);

  return (
    <div className="mc-scroll" ref={ref} tabIndex={0} aria-label="Conversation">
      <ol className="mc-log" role="log" aria-live="polite" aria-relevant="additions">
        <li className="mc-row mc-row-assistant">
          <div className="mc-bubble mc-bubble-assistant">
            <span className="mc-sr">Assistant: </span>
            {greeting}
          </div>
        </li>
        {messages.map((m) => (
          <li key={m.id} className={`mc-row mc-row-${m.role}`}>
            <div className={`mc-bubble mc-bubble-${m.role}`}>
              <span className="mc-sr">{m.role === "user" ? "You: " : "Assistant: "}</span>
              {m.text}
            </div>
            {showTimestamps && <time className="mc-time" dateTime={new Date(m.ts).toISOString()}>{time(m.ts)}</time>}
          </li>
        ))}
      </ol>
      {leadForm}
      {typing && (
        <div className="mc-typing" role="status">
          <span className="mc-dots" aria-hidden="true"><i /><i /><i /></span>
          <span>Assistant is typing</span>
        </div>
      )}
    </div>
  );
}
