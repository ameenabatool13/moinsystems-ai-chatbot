// Fails if the built bundle contains anything that looks like a secret.
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

const dir = "dist";
const patterns = [
  [/sk-[A-Za-z0-9_-]{20,}/, "OpenAI-style key"],
  [/sk-ant-[A-Za-z0-9_-]{10,}/, "Anthropic-style key"],
  [/postgres(ql)?(\+\w+)?:\/\/[^\s"']+:[^\s"']+@/i, "database URL with password"],
  [/(api[_-]?key|secret|password|token)["']?\s*[:=]\s*["'][A-Za-z0-9_\-]{16,}["']/i, "hard-coded credential"],
  [/smtp/i, "SMTP reference (email logic belongs on the backend)"],
];
let bad = 0;
for (const file of readdirSync(dir)) {
  if (!/\.(js|css|html)$/.test(file)) continue;
  const text = readFileSync(join(dir, file), "utf8");
  for (const [re, label] of patterns) {
    if (re.test(text)) {
      console.error(`FAIL ${file}: ${label}`);
      bad++;
    }
  }
}
if (bad) process.exit(1);
console.log("OK: no secrets or backend logic found in dist/");
