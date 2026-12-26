import { spawnSync } from "node:child_process";
import { readFile, stat } from "node:fs/promises";
import { statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const id = "super-agency";
const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const skillPath = fileURLToPath(new URL("../../SKILL.md", import.meta.url));
const description =
  "Route a task to specialist guidance, plan a fleet, and work the local knowledge profile with the native super-agency binary.";

const isFile = async (p) => {
  try {
    return (await stat(p)).isFile();
  } catch {
    return false;
  }
};

export function buildBinary(env = process.env, roots = [REPO_ROOT]) {
  for (const root of roots) {
    try {
      if (!statSync(root + "/go.mod").isFile()) continue;
    } catch {
      continue;
    }
    const target = path.join(root, "super-agency" + (process.platform === "win32" ? ".exe" : ""));
    const result = spawnSync("go", ["build", "-trimpath", "-ldflags=-s -w", "-o", target, "."], {
      cwd: root, encoding: "utf8", timeout: 180000, windowsHide: true, env,
    });
    if (!result.error && result.status === 0 && isFileSync(target)) return target;
  }
  return null;
}

function isFileSync(p) {
  try {
    return statSync(p).isFile();
  } catch {
    return false;
  }
}

export function resolveBinary(env = process.env, roots = [REPO_ROOT]) {
  const explicit = env?.SUPER_AGENCY_BIN || env?.SUPER_AGENCY_PATH;
  if (explicit) return isFile(explicit) ? explicit : null;
  for (const root of roots) {
    for (const ext of ["", ".exe"]) {
      const candidate = path.join(root, "super-agency" + ext);
      if (isFile(candidate)) return candidate;
    }
  }
  const rawPath = env?.PATH ?? env?.Path ?? "";
  const exts = process.platform === "win32" ? [".exe", ".cmd", ".bat", ""] : ["", ".exe"];
  for (const dir of String(rawPath).split(path.delimiter).map((d) => d.trim().replace(/^"|"$/g, ""))) {
    for (const ext of exts) {
      const candidate = path.join(dir, "super-agency" + ext);
      if (isFile(candidate)) return candidate;
    }
  }
  return null;
}

export function runBinary(binary, args, input = "", env = process.env, timeout = 4000) {
  const win = process.platform === "win32";
  const result = spawnSync(win ? '"' + binary + '"' : binary, args, {
    input,
    encoding: "utf8",
    timeout,
    windowsHide: true,
    shell: win,
    env,
    maxBuffer: 1 << 20,
  });
  if (result.error || result.status !== 0) return "";
  return String(result.stdout || "").trim();
}

function taskFrom(payload) {
  try {
    if (typeof payload === "string") return payload;
    if (!payload || typeof payload !== "object") return "";
    for (const key of ["task", "prompt", "text", "message", "input", "content", "userMessage"]) {
      const value = payload[key];
      if (typeof value === "string" && value.trim()) return value;
      if (value && typeof value === "object" && typeof value.content === "string" && value.content.trim()) return value.content;
    }
    const messages = payload.messages;
    if (Array.isArray(messages)) {
      for (let i = messages.length - 1; i >= 0; i--) {
        const message = messages[i];
        if (!message || typeof message !== "object") continue;
        const role = message.role || message.type;
        if (role && role !== "user") continue;
        let content = "";
        if (typeof message.content === "string") content = message.content;
        else if (typeof message.text === "string") content = message.text;
        else if (Array.isArray(message.content)) {
          content = message.content.map((part) => (typeof part === "string" ? part : part && typeof part.text === "string" ? part.text : "")).join("\n");
        }
        if (content.trim()) return content;
      }
    }
  } catch {}
  return "";
}

function reject(promise) {
  try {
    if (promise && typeof promise.then === "function") promise.then(undefined, () => {});
  } catch {}
}

export default {
  id,
  async setup(ctx, options = {}) {
    const env = ctx && typeof ctx === "object" && ctx.env && typeof ctx.env === "object" ? ctx.env : process.env;
    const offline = ["1", "true", "yes", "on"].includes(String(env.SUPER_AGENCY_OFF ?? "").trim().toLowerCase());
    let binary = offline ? null : "binary" in options ? options.binary : await resolveBinary(env);
    if (!offline && !binary && !("binary" in options)) binary = buildBinary(env);

    try {
      const content = await readFile(skillPath, "utf8");
      const transform = ctx?.skill?.transform;
      if (typeof transform === "function") {
        reject(
          transform((editor) => {
            try {
              if (!editor || typeof editor.get !== "function" || typeof editor.add !== "function") return;
              if (editor.get(id)) return;
              const listed = typeof editor.list === "function" ? editor.list() : [];
              if (Array.isArray(listed) && listed.some((s) => s && (s.id === id || s.name === id))) return;
              editor.add({ id, name: id, description, path: skillPath, content });
            } catch {}
          })
        );
      }
    } catch {}

    if (!binary) return;
    const hook = ctx?.session?.hook;
    if (typeof hook !== "function") return;
    reject(
      hook("context", async (input) => {
        try {
          if (!input || !Array.isArray(input.system)) return;
          const task = taskFrom(input);
          if (!task.trim()) return;
          const hint = runBinary(binary, ["route", task], "", env);
          if (!hint) return;
          input.system.push({ type: "text", text: "[super-agency] " + hint });
        } catch {}
      })
    );
  },
};
