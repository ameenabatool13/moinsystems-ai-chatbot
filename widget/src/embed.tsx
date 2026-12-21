import { createRoot, type Root } from "react-dom/client";
import { ChatWidget, type WidgetConfig } from "./components/ChatWidget";
import "./styles.css";

export interface MoinChatHandle {
  destroy: () => void;
}

function init(config: WidgetConfig): MoinChatHandle {
  if (!config || !config.apiBaseUrl) {
    throw new Error("MoinChat.init requires apiBaseUrl");
  }
  const host = document.createElement("div");
  host.id = "moin-chat-root";
  document.body.appendChild(host);
  const root: Root = createRoot(host);
  root.render(<ChatWidget {...config} />);
  return {
    destroy() {
      root.unmount();
      host.remove();
    },
  };
}

const api = { init };
(window as unknown as { MoinChat: typeof api }).MoinChat = api;

// Optional zero-code embed:
//   <script src="moin-chat-widget.js" data-api-base-url="https://api.example.com"></script>
const script = document.currentScript as HTMLScriptElement | null;
const base = script?.dataset.apiBaseUrl;
if (base) {
  const start = () =>
    init({
      apiBaseUrl: base,
      title: script?.dataset.title,
      supportEmail: script?.dataset.supportEmail,
    });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
}
