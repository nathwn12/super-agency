import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import plugin from "./index.js";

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
