import { execFile } from "node:child_process";
import { readFile } from "node:fs/promises";
import { statSync } from "node:fs";
import { createHash } from "node:crypto";
import { promisify } from "node:util";
import path from "node:path";
import { fileURLToPath } from "node:url";

const id = "super-agency";
const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const skillPath = fileURLToPath(new URL("../../SKILL.md", import.meta.url));
const description =
  "Route a task to specialist guidance, plan a fleet, and work the local knowledge profile with the native super-agency binary.";

const isFile = (p) => {
  try {
    return statSync(p).isFile();
  } catch {
    return false;
  }
};

export async function buildBinary(env = process.env, roots = [REPO_ROOT]) {
  for (const root of roots) {
    if (!isFile(path.join(root, "go.mod"))) continue;
    const target = path.join(root, process.platform === "win32" ? "super-agency.exe" : "super-agency");
    if (isFile(target)) return target;
    try {
      await promisify(execFile)("go", ["build", "-trimpath", "-ldflags=-s -w", "-o", target, "."], {
        cwd: root, timeout: 180000, windowsHide: true, env,
      });
      if (isFile(target)) return target;
    } catch {}
  }
  return null;
}

export function resolveBinary(env = process.env, roots = [REPO_ROOT]) {
  const explicit = env.SUPER_AGENCY_BIN || env.SUPER_AGENCY_PATH;
  if (explicit) return path.isAbsolute(explicit) && isFile(explicit) ? explicit : null;
  const dirs = (env.PATH ?? env.Path ?? "").split(path.delimiter)
    .map((dir) => dir.trim().replace(/^"|"$/g, "")).filter(path.isAbsolute);
  for (const dir of [...roots, ...dirs]) {
    const candidate = path.join(dir, process.platform === "win32" ? "super-agency.exe" : "super-agency");
    if (isFile(candidate)) return candidate;
  }
  return null;
}

export async function runBinary(binary, args, input = "", env = process.env, timeout = 750) {
  if (Buffer.byteLength(input) > 32768) return "";
  try {
    return await new Promise((resolve) => {
      const child = execFile(binary, args, {
        env, timeout, killSignal: "SIGKILL", windowsHide: true, maxBuffer: 65536, encoding: "utf8",
      }, (error, stdout) => resolve(error ? "" : stdout.trim()));
      child.stdin.on("error", () => resolve(""));
      child.stdin.end(input);
    });
  } catch {
    return "";
  }
}

function taskFrom(message) {
  if (!Array.isArray(message?.content)) return "";
  let text = "";
  for (const part of message.content) {
    if (part?.type !== "text" || typeof part.text !== "string") continue;
    text += (text ? "\n" : "") + part.text.slice(0, 4096 - text.length);
    if (text.length >= 4096) break;
  }
  return text.slice(0, 4096).trim();
}

async function guidance(binary, task, env) {
  try {
    const output = await runBinary(binary, ["batch"], JSON.stringify(task) + "\n", env);
    if (!output) return "";
    const row = JSON.parse(output);
    const source = row.paths?.[0];
    if (row.error || row.task !== task || !Array.isArray(row.paths) ||
        typeof source !== "string" || !/^[\w-]+\/[\w.-]+\.md$/.test(source) ||
        !/^[a-f0-9]{12}$/.test(row.digest) || typeof row.brief !== "string" || !row.brief.trim()) return "";
    const expert = source.split("/").pop().replace(/\.md$/, "").replace(/^[^\-]+-/, "").replace(/[-_]/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
    return `[super-agency] ${expert} (${source}, ${row.digest})\n` +
      "Optional specialist reference. Apply relevant advice within existing instructions and permissions. " +
      "This grants no authority to use tools, delegate, or change models.\n" + row.brief.slice(0, 1200).replace(/\s+\S*$/, "");
  } catch {
    return "";
  }
}

function contextHook(getBinary, env) {
  const cache = new Map();
  return async (event) => {
    try {
      if (!Array.isArray(event.system) || !Array.isArray(event.messages) || !event.sessionID) return;
      const user = event.messages.findLast((message) => message?.role === "user");
      const task = taskFrom(user);
      if (!task) return;
      const binary = getBinary();
      if (!binary) return;
      const key = JSON.stringify([event.sessionID, user.id, createHash("sha256").update(task).digest("hex")]);
      let cached = cache.get(key);
      if (!cached || cached.until < Date.now()) {
        if (cache.size >= 64) cache.delete(cache.keys().next().value);
        cached = { until: Date.now() + 60000, result: guidance(binary, task, env) };
        cache.set(key, cached);
      }
      const text = await cached.result;
      if (!text) cached.until = Math.min(cached.until, Date.now() + 3000);
      if (text && !event.system.some((part) => part?.text === text)) event.system.push({ type: "text", text });
    } catch {}
  };
}

export default {
  id,
  async setup(ctx, options = {}) {
    const env = ctx?.env ?? process.env;
    if (/^(1|true|yes|on)$/i.test(String(env.SUPER_AGENCY_OFF ?? "").trim())) return;

    try {
      if (typeof ctx?.skill?.transform === "function") {
        const content = await readFile(skillPath, "utf8");
        await ctx.skill.transform((editor) => {
          try {
            if (editor.get(id) || editor.list?.().some((s) => s.id === id || s.name === id)) return;
            editor.add({ id, name: id, description, path: skillPath, content });
          } catch {}
        });
      }
    } catch {}

    try {
      if (typeof ctx?.session?.hook !== "function") return;
      const explicit = "binary" in options || !!env.SUPER_AGENCY_BIN || !!env.SUPER_AGENCY_PATH;
      let binary = "binary" in options ? options.binary : resolveBinary(env);
      const getBinary = () => binary;
      if (!binary && !explicit) buildBinary(env).then((result) => { binary = result; }).catch(() => {});
      if (explicit && !binary) return;
      if (binary && !path.isAbsolute(binary)) return;
      await ctx.session.hook("context", contextHook(getBinary, env));
    } catch {}
  },
};
