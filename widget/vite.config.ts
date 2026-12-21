/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// `npm run dev` serves index.html (demo page).
// `npm run build` emits a portable static bundle:
//   dist/moin-chat-widget.js  (IIFE, React bundled in, exposes window.MoinChat)
//   dist/moin-chat-widget.css
export default defineConfig({
  plugins: [react()],
  define: { "process.env.NODE_ENV": JSON.stringify("production") },
  build: {
    lib: {
      entry: "src/embed.tsx",
      name: "MoinChat",
      formats: ["iife"],
      fileName: () => "moin-chat-widget.js",
      cssFileName: "moin-chat-widget",
    },
    sourcemap: false,
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["src/test/setup.ts"],
    css: false,
  },
});
