import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { ChildProcess } from "node:child_process";
import plugin, { resolveBinary, runBinary } from "./index.js";

const skillPath = fileURLToPath(new URL("../../SKILL.md", import.meta.url));
const skillText = await readFile(skillPath, "utf8");

function host({ get } = {}) {
  const state = { received: null, added: [], addReturns: "ignored", callReturn: null };
  const editor = {
    get: get ?? (() => undefined),
    add(entry) {
      state.added.push(entry);
      return state.addReturns;
    },
  };
  const tool = { transform() { throw new Error("tool domain must not be registered"); } };
  const command = { transform() { throw new Error("command domain must not be registered"); } };
  const skill = {
    transform(callback) {
      state.received = callback;
      state.callReturn = callback(editor);
      return Promise.resolve();
    },
  };
  return { ctx: { skill, tool, command }, state };
}

test("registers only the skill with real markdown content", async () => {
  const { ctx, state } = host();
  await plugin.setup(ctx);
  assert.equal(typeof state.received, "function");
  assert.equal(state.callReturn, undefined);
  assert.equal(state.added.length, 1);
  const entry = state.added[0];
  assert.equal(entry.id, "super-agency");
  assert.equal(entry.name, "super-agency");
  assert.equal(entry.path, skillPath);
  assert.equal(entry.content, skillText);
  assert.equal(typeof entry.description, "string");
  assert.ok(entry.description.length > 0);
});

test("duplicate registration is skipped", async () => {
  const { ctx, state } = host({ get: (id) => ({ id }) });
  await plugin.setup(ctx);
  assert.equal(state.added.length, 0);
});

test("a rejected transform never breaks setup", async () => {
  const ctx = { skill: { transform: () => Promise.reject(new Error("host rejected")) } };
  await assert.doesNotReject(() => plugin.setup(ctx));
});

test("missing or partial hosts resolve without throwing", async () => {
  for (const ctx of [undefined, null, {}, { skill: {} }, { skill: { transform: null } }]) {
    await assert.doesNotReject(() => plugin.setup(ctx));
  }
});

test("sources stay machine independent", async () => {
  for (const file of ["index.js", "index.test.js"]) {
    const text = await readFile(fileURLToPath(new URL(file, import.meta.url)), "utf8");
    assert.equal(/(^|[\s"'(])[A-Za-z]:[\\/]/m.test(text), false, file + " contains a drive path");
    const home = ["", "Users", ""].join("/");
    const owner = ["na", "than"].join("");
    assert.equal(text.includes(home), false, file + " contains a user home path");
    assert.equal(new RegExp(owner, "i").test(text), false, file + " contains a machine name");
  }
});

async function register(env, binary) {
  const hooks = new Map();
  const session = { hook(name, callback) { hooks.set(name, callback); } };
  await plugin.setup({ session, env }, binary ? { binary } : {});
  return hooks;
}

function request(text, id = "msg1") {
  return {
    sessionID: "ses1",
    system: [{ type: "text", text: "Original" }],
    messages: [
      { role: "user", id, content: [{ type: "text", text }, { type: "file", text: "Ignored" }] },
      { role: "assistant", content: [{ type: "text", text: "Ignored" }] },
    ],
    tools: {},
    options: {},
  };
}

test("OFF skips all registrations and an invalid explicit path skips routing", async () => {
  const { ctx, state } = host();
  await plugin.setup({ ...ctx, env: { SUPER_AGENCY_OFF: " On " } });
  assert.equal(state.received, null);
  assert.equal((await register({ SUPER_AGENCY_OFF: "1" }, process.execPath)).size, 0);
  assert.equal((await register({ SUPER_AGENCY_BIN: "relative" })).size, 0);
});

test("direct child input is literal and bounded; failures resolve empty", async () => {
  const literal = 'hello " & echo $(whoami)\n--help 🧪';
  const echo = ["-e", "process.stdin.pipe(process.stdout)"];
  assert.equal(await runBinary(process.execPath, echo, literal), literal);
  assert.equal(await runBinary(process.execPath, echo, "a".repeat(32769)), "");
  assert.equal(await runBinary(process.execPath, ["-e", "console.log('x'.repeat(70000))"]), "");
  assert.equal(await runBinary(process.execPath, ["-e", "process.exit(2)"]), "");
  assert.equal(await runBinary(process.execPath, ["-e", "setInterval(()=>{},1000)"], "", process.env, 50), "");
  assert.equal(await runBinary(process.execPath + ".missing", [], literal), "");
});

test("a missing executable leaves context intact", async () => {
  const hook = (await register(process.env, process.execPath + ".missing")).get("context");
  const event = request("React frontend components");
  await hook(event);
  assert.deepEqual(event, request("React frontend components"));
  await hook(null);
});

const binary = resolveBinary();
test("native batch: one child per turn, one brief per request, no task in argv", { skip: !binary }, async (t) => {
  const hooks = await register(process.env, binary);
  assert.deepEqual([...hooks.keys()], ["context"]);
  const hook = hooks.get("context");
  const task = "Implement React frontend components";
  const spawn = t.mock.method(ChildProcess.prototype, "spawn");
  const a = request(task);
  const b = request(task);
  await Promise.all([hook(a), hook(b)]);
  await hook(a);
  assert.deepEqual(a, b);
  assert.equal(a.system.length, 2);
  assert.match(a.system.pop().text, /^\[super-agency\] Frontend Developer \(engineering\/engineering-frontend-developer\.md, [a-f0-9]{12}\)\n[\s\S]*\*\*Role\*\*/);
  assert.deepEqual(a, request(task));
  assert.deepEqual(spawn.mock.calls.map((c) => c.arguments[0].args), [[binary, "batch"]]);
  const next = request(task, "msg2");
  await hook(next);
  assert.equal(spawn.mock.callCount(), 2);
  next.messages.push({ role: "user", content: [{ type: "file" }] });
  await hook(next);
  assert.equal(spawn.mock.callCount(), 2);
  const unknown = request("hello");
  await hook(unknown);
  assert.deepEqual(unknown, request("hello"));
});
