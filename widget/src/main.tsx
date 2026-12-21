// Dev entry only (npm run dev). The production bundle uses src/embed.tsx.
import { createRoot } from "react-dom/client";
import { ChatWidget } from "./components/ChatWidget";
import "./styles.css";

createRoot(document.getElementById("app")!).render(
  <ChatWidget
    apiBaseUrl={import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000"}
    startOpen
  />,
);
