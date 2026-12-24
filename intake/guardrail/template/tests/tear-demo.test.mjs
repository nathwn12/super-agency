import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

// Tear pass-1 slot (ledger e4/h): replace the body with the repo's real
// tear target when the Phase 1 audit names it. Keep the filename, or
// rename it and update tear_pass1.evidence in guardrail-evidence.json.
test("tear pass-1 template slot", async () => {
  const manifest = JSON.parse(
    await readFile(new URL("../guardrail-evidence.json", import.meta.url), "utf8"),
  );
  assert.equal(manifest.fixed_tags.length, 1);
  assert.equal(manifest.reported_fixed_tag_count, 1);
});
