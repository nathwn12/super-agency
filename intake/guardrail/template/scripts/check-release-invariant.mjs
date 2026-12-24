import { readFile } from "node:fs/promises";

// Ledger (e)6 + (h): 1 product = 1 fixed-tag release. Fails closed:
// any mismatch prints FAIL and exits non-zero. Optional argv[2] is a
// manifest path; default is ./guardrail-evidence.json.
const path = process.argv[2] ?? "guardrail-evidence.json";
const manifest = JSON.parse(
  (await readFile(path, "utf8")).replace(/^\uFEFF/, ""),
);
const failures = [];

if (!manifest.product || typeof manifest.product !== "string") {
  failures.push("product missing");
}
if (!Array.isArray(manifest.fixed_tags)) {
  failures.push("fixed_tags missing");
} else {
  if (manifest.fixed_tags.length !== 1) {
    failures.push(`fixed_tags count=${manifest.fixed_tags.length}, want 1`);
  }
  const expected = `${manifest.product}-release`;
  if (manifest.fixed_tags[0] !== expected) {
    failures.push(`fixed_tags[0]=${manifest.fixed_tags[0]}, want ${expected}`);
  }
}
if (
  manifest.reported_fixed_tag_count !== undefined &&
  Array.isArray(manifest.fixed_tags) &&
  manifest.reported_fixed_tag_count !== manifest.fixed_tags.length
) {
  failures.push(
    `reported_fixed_tag_count=${manifest.reported_fixed_tag_count}, want ${manifest.fixed_tags.length}`,
  );
}

if (failures.length > 0) {
  for (const failure of failures) console.log(`FAIL release_invariant ${failure}`);
  process.exit(1);
}
console.log(
  `PASS release_invariant product=${manifest.product} fixed_tag=${manifest.fixed_tags[0]} count=1`,
);
