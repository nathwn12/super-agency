import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { join, relative } from 'node:path';
import test from 'node:test';

const hook = fileURLToPath(new URL('./route.mjs', import.meta.url));
const root = fileURLToPath(new URL('../', import.meta.url));
const manifest = JSON.parse(readFileSync(join(root, '.muse-plugin', 'plugin.json'), 'utf8'));
const marker = '[Super Agency / auto]';

function runHook(input) {
  const payload = typeof input === 'string' ? input : JSON.stringify(input);
  const result = spawnSync(process.execPath, [hook], { input: payload, encoding: 'utf8' });
  assert.equal(result.status, 0, result.stderr);
  assert.equal(result.stderr, '');
  const lines = result.stdout.trim().split(/\r?\n/);
  assert.equal(lines.length, 1, 'exactly one JSON object on stdout');
  const out = JSON.parse(lines[0]);
  assert.deepEqual(Object.keys(out), ['hookSpecificOutput']);
  assert.equal(out.hookSpecificOutput.hookEventName, 'UserPromptSubmit');
  assert.equal(typeof out.hookSpecificOutput.additionalContext, 'string');
  assert.equal('additional_context' in out.hookSpecificOutput, false);
  return out.hookSpecificOutput.additionalContext;
}

function musePayload(prompt, extra = {}) {
  return {
    hook_event_name: 'UserPromptSubmit',
    prompt,
    session_id: '00000000-0000-4000-8000-000000000000',
    cwd: root,
    transcript_path: 'transcript.jsonl',
    model: 'muse-ember-1.1',
    permission_mode: 'default',
    turn_id: 'turn-1',
    ...extra,
  };
}

test('official UserPromptSubmit payload shape returns camelCase output', () => {
  const ctx = runHook(musePayload('Build a checkout API with database migration, accessibility and rollback verification.'));
  assert.ok(ctx.includes(marker));
  assert.match(ctx, /Database Reliability Engineer|Backend Architect|Accessibility Auditor/);
});

test('domain prompt yields specialist guidance', () => {
  const ctx = runHook(musePayload('I need to build a payment checkout API, migrate the database schema, and run accessibility and regression tests.'));
  assert.ok(ctx.includes(marker));
  assert.match(ctx, /Backend Architect/);
  assert.match(ctx, /Database Reliability Engineer/);
  assert.match(ctx, /row parity|retry safety|API parity/);
});

test('ambiguous prompt yields no false confident match', () => {
  assert.equal(runHook(musePayload('Help me with the thing')), '');
  assert.equal(runHook(musePayload('what is a database index?')), '');
  assert.equal(runHook(musePayload('Hello, how are you?')), '');
});

test('opt-out silence', () => {
  assert.equal(runHook(musePayload('Do not use super agency, build a checkout API and migrate the database.')), '');
  assert.equal(runHook(musePayload('Skip super-agency, build a checkout API and migrate the database.')), '');
  assert.equal(runHook(musePayload('Without the super agency, plan a fleet for the checkout migration.')), '');
  const solo = runHook(musePayload('No subagents. Do it yourself inline. Build a checkout API and migrate the database.'));
  assert.ok(solo.includes(marker));
  assert.equal(solo.includes('team'), false);
});

test('child session silence', () => {
  assert.equal(runHook(musePayload('Build a checkout API and migrate the database.', { agent_id: 'worker-1', agent_type: 'general' })), '');
});

test('fail-open on malformed JSON and empty stdin', () => {
  assert.equal(runHook('{not valid json'), '');
  assert.equal(runHook(''), '');
  assert.equal(runHook('[]'), '');
});

test('manifest and every file under muse-plugin contain zero absolute paths', () => {
  assert.equal(manifest.schemaVersion, 1);
  assert.equal(manifest.name, 'super-agency');
  assert.equal(manifest.displayName, 'Super Agency');
  assert.equal(manifest.version, '1.1.0');
  assert.equal(manifest.compat.source, 'native');
  assert.equal(manifest.compat.manifestDir, '.muse-plugin');
  assert.deepEqual(manifest.capabilities.mcpServers, []);
  assert.deepEqual(manifest.capabilities.reminders, []);
  assert.equal(manifest.capabilities.skills.length, 1);
  assert.equal(manifest.capabilities.commands.length, 1);
  assert.equal(manifest.capabilities.hooks.length, 1);
  const [hookEntry] = manifest.capabilities.hooks;
  assert.equal(hookEntry.id, 'route');
  assert.equal(hookEntry.event, 'UserPromptSubmit');
  assert.deepEqual(hookEntry.command, ['node', 'hooks/route.mjs']);
  assert.equal(hookEntry.timeoutMs, 5000);
  assert.equal(hookEntry.statusMessage, 'Routing super-agency');

  const driveAbs = new RegExp('[A-Za-z]:[\\\\/]');
  const usersAbs = '/' + 'Users' + '/';
  const files = [];
  function walk(dir) {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const full = join(dir, entry.name);
      if (entry.isDirectory()) walk(full);
      else if (entry.isFile()) files.push(full);
    }
  }
  walk(root);
  assert.ok(files.length >= 8);
  for (const file of files) {
    const text = readFileSync(file, 'utf8');
    assert.equal(driveAbs.test(text), false, 'drive path in ' + relative(root, file));
    assert.equal(text.includes(usersAbs), false, 'home path in ' + relative(root, file));
  }
  for (const cap of [...manifest.capabilities.skills, ...manifest.capabilities.commands]) {
    assert.ok(!cap.path.includes('\\'));
    assert.ok(!cap.path.split('/').includes('..'));
    assert.ok(!cap.path.startsWith('/'));
    assert.ok(statSync(join(root, ...cap.path.split('/'))).isFile());
  }
});
