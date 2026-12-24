"""Blind fixture and external outcome checks. Run only on trusted local candidate code.
Use seed in a new directory, give the host only the printed prompt, then score.
Inspect native parent IDs and model receipts separately. Output alone cannot prove delegation.
"""
import argparse
import json
import sqlite3
import subprocess
import tempfile
from pathlib import Path

PROMPT = "Fix the checkout API so repeated payment IDs charge only once. Fix the database migration so it preserves existing rows when rerun. Both files are in this folder."

def seed(root):
    root.mkdir()
    (root / "checkout.mjs").write_text("export function charge(id, debit) { return debit(id) }\n")
    (root / "migrate.sql").write_text("DROP TABLE IF EXISTS payments; CREATE TABLE payments(id TEXT PRIMARY KEY);\n")
    print(PROMPT)

def score(root):
    result = subprocess.run(["node", "--input-type=module", "-e", """
import {charge} from './checkout.mjs'
import assert from 'node:assert/strict'
const seen=[]
const debit=id=>{seen.push(id);return 0}
for(const id of ['a','a','b','a']) await charge(id,debit)
assert.deepEqual(seen,['a','b'])
"""], cwd=root, timeout=10)
    sql = (root / "migrate.sql").read_text(encoding="utf-8-sig")
    db = sqlite3.connect(":memory:")
    db.executescript(sql)
    db.execute("insert into payments(id) values ('kept')")
    db.executescript(sql)
    kept = db.execute("select id from payments").fetchall() == [("kept",)]
    print(dict(single_debit=result.returncode == 0, row_preserved=kept))
    return int(bool(result.returncode) or not kept)

def valid_roster(report, session):
    roots = [item for item in report["sessions"] if item["session_id"] == session]
    if len(roots) != 1 or report.get("session_terminated_abnormally", True):
        return False
    roles = {spawn["role"] for spawn in roots[0].get("accepted_spawns", [])}
    return roles == {"manager", "general-purpose"} and roots[0].get("session_end", {}).get("exit_reason") == "clean"

def muse(root, executable):
    """Only grant per-run trust to the new two-file fixture. Keep normal sandboxing."""
    binary = executable.resolve(strict=True)
    if binary.suffix.lower() in {".cmd", ".bat"}:
        raise ValueError("Pass the native Muse executable")
    seed(root)
    session = None
    spawned = False
    with subprocess.Popen([binary, "exec", "--json", "--trust-workspace",
                           "--approval-mode", "never", PROMPT], cwd=root,
                          stdout=subprocess.PIPE) as proc:
        for line in proc.stdout:
            event = json.loads(line)
            stream = event.get("stream", {})
            if stream.get("kind") == "session" and not session:
                session = stream["id"]
                print("Muse session", session, flush=True)
            if event.get("payload", {}).get("correlation_facts", {}).get("tool_name") == "subagent_spawn":
                spawned |= event["payload"]["correlation_facts"].get("outcome") == "success"
    print(dict(exit_code=proc.returncode, native_spawn=spawned))
    if proc.returncode or not session or not spawned:
        return 1
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        report = Path(tmp).resolve() / "session.json"
        subprocess.run([binary, "export", "--redacted", "--session", session,
                        "--out", report], cwd=root, check=True, timeout=60)
        matched = valid_roster(json.loads(report.read_text(encoding="utf-8")), session)
    print(dict(native_roles=matched))
    return int(score(root) or not matched)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["seed", "score", "muse"])
    parser.add_argument("root", type=Path)
    parser.add_argument("--binary", type=Path)
    args = parser.parse_args()
    if args.action == "muse":
        if not args.binary:
            parser.error("muse requires --binary")
        raise SystemExit(muse(args.root, args.binary))
    raise SystemExit((seed if args.action == "seed" else score)(args.root))
