import test from "node:test";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import plugin from "./index.js";

function mockCtx() {
  const calls = {};
  const wrap = (name) => ({ transform(fn) { calls[name] = fn; } });
  return { calls, ctx: { skill: wrap("skill"), tool: wrap("tool"), command: wrap("command") } };
}

test("plugin id and entry points resolve next to the binary", () => {
  assert.equal(plugin.id, "super-agency");
  const { ctx, calls } = mockCtx();
  plugin.setup(ctx);
  const skills = calls.skill([]);
  assert.equal(skills.length, 1);
  assert.equal(skills[0].path, fileURLToPath(new URL("../../SKILL.md", import.meta.url)));
  assert.equal(skills[0].executable, fileURLToPath(new URL("../../super-agency.exe", import.meta.url)));
  const norm = (p) => p.replaceAll("\\", "/");
  assert.equal(norm(skills[0].path).endsWith("super-agency/SKILL.md"), true);
  assert.equal(norm(skills[0].executable).endsWith("super-agency/super-agency.exe"), true);
  const tools = calls.tool({});
  assert.equal(tools.super_agency.executable, skills[0].executable);
  for (const name of ["recall", "validate", "capture", "promote", "dispatch", "proof"]) {
    assert.equal(tools.super_agency.description.includes(name), true);
  }
  assert.equal(tools.super_agency.description.includes("Python-backed"), false);
  const commands = calls.command({});
  assert.equal(commands["super-agency"].executable, skills[0].executable);
});

test("setup is a no-op with missing ctx or APIs", () => {
  assert.doesNotThrow(() => plugin.setup(undefined));
  assert.doesNotThrow(() => plugin.setup(null));
  assert.doesNotThrow(() => plugin.setup({}));
  assert.doesNotThrow(() => plugin.setup({ skill: {}, tool: { transform: 1 }, command: null }));
});
