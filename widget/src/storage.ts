import type { LeadState } from "./api/types";

export interface StoredMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  ts: number;
}

export interface StoredChat {
  token: string | null;
  messages: StoredMessage[];
  leadState: LeadState | null;
}

const KEY = "moin-chat-v1";
const MAX_MESSAGES = 100;

// sessionStorage: survives a refresh, ends with the tab. Every call is guarded
// because storage can be blocked (private mode, third-party contexts).
export function loadChat(): StoredChat {
  try {
    const raw = sessionStorage.getItem(KEY);
    if (!raw) return empty();
    const data = JSON.parse(raw) as Partial<StoredChat>;
    return {
      token: typeof data.token === "string" ? data.token : null,
      messages: Array.isArray(data.messages) ? data.messages.slice(-MAX_MESSAGES) : [],
      leadState: data.leadState ?? null,
    };
  } catch {
    return empty();
  }
}

export function saveChat(chat: StoredChat): void {
  try {
    sessionStorage.setItem(
      KEY,
      JSON.stringify({ ...chat, messages: chat.messages.slice(-MAX_MESSAGES) }),
    );
  } catch {
    /* storage unavailable: the chat still works, it just won't survive a refresh */
  }
}

export function clearChat(): void {
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    /* ignore */
  }
}

function empty(): StoredChat {
  return { token: null, messages: [], leadState: null };
}
