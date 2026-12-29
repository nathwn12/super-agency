// Sync the canonical shipped Muse hooks (muse-plugin/hooks/) into the
// automatic/ test/bench harness. automatic/ must never be hand-edited for
// these files; edit muse-plugin/hooks/ and run this script instead.
//
// Usage:
//   node scripts/sync-hooks.mjs           copy canonical -> automatic/
//   node scripts/sync-hooks.mjs --check   fail if any copy has drifted
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';

const root = fileURLToPath(new URL('..', import.meta.url));
const FILES = ['router.mjs', 'quality.mjs', 'specialists.json', 'glossary.json'];
const check = process.argv.includes('--check');
const norm = (s) => s.replace(/\r\n/g, '\n');

let drift = 0;
for (const file of FILES) {
  const src = join(root, 'muse-plugin', 'hooks', file);
  const dst = join(root, 'automatic', file);
  const text = readFileSync(src, 'utf8');
  let current = '';
  try { current = readFileSync(dst, 'utf8'); } catch {}
  if (norm(current) === norm(text)) continue;
  if (check) {
    console.error('DRIFT automatic/' + file + ' differs from muse-plugin/hooks/' + file);
    drift++;
  } else {
    writeFileSync(dst, norm(text));
    console.log('synced automatic/' + file);
  }
}
if (drift) process.exit(1);
console.log(check ? 'PASS hooks in sync' : 'done');
