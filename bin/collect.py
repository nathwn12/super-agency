#!/usr/bin/env python3
"""Collect and validate JSON/JSONL receipts. Stdlib only.

Usage: python bin/collect.py [receipts-dir]   (default ./receipts)
Prints {"count", "verdicts", "failures", "tasks"} as JSON.
Exits nonzero when any receipt is malformed or misses required fields.
"""
import json
import sys
from pathlib import Path

REQUIRED = ("task_id", "seat", "verdict", "evidence", "ts")
EVIDENCE_REQUIRED = ("pointer", "command", "excerpt")


def validate(rec):
    """Return an error string, or None when the receipt is valid."""
    if not isinstance(rec, dict):
        return "receipt is not a JSON object"
    for field in REQUIRED:
        if field not in rec or rec[field] in ("", None):
            return "missing required field: %s" % field
    if not isinstance(rec["evidence"], list) or not rec["evidence"]:
        return "evidence must be a non-empty list"
    for i, item in enumerate(rec["evidence"]):
        if not isinstance(item, dict):
            return "evidence[%d] is not an object" % i
        for field in EVIDENCE_REQUIRED:
            if field not in item or item[field] in ("", None):
                return "evidence[%d] missing required field: %s" % (i, field)
    return None


def load_file(path):
    """Yield (record, error) pairs from one .json or .jsonl file."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        yield None, "unreadable: %s" % exc
        return
    if path.suffix.lower() == ".jsonl":
        lines = [ln for ln in text.splitlines() if ln.strip()]
        if not lines:
            yield None, "empty file"
            return
        for ln in lines:
            try:
                yield json.loads(ln), None
            except json.JSONDecodeError as exc:
                yield None, "invalid JSON: %s" % exc
    else:
        try:
            yield json.loads(text), None
        except json.JSONDecodeError as exc:
            yield None, "invalid JSON: %s" % exc


def collect(directory):
    directory = Path(directory)
    verdicts = {}
    failures = []
    tasks = []
    if not directory.is_dir():
        failures.append({"file": str(directory), "error": "receipts dir not found"})
        return {"count": 0, "verdicts": verdicts, "failures": failures, "tasks": tasks}
    for path in sorted(directory.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in (".json", ".jsonl"):
            continue
        for rec, error in load_file(path):
            if error is None:
                error = validate(rec)
            if error is not None:
                failures.append({
                    "file": str(path),
                    "task_id": rec.get("task_id") if isinstance(rec, dict) else None,
                    "error": error,
                })
                continue
            verdicts[rec["verdict"]] = verdicts.get(rec["verdict"], 0) + 1
            tasks.append({"task_id": rec["task_id"], "verdict": rec["verdict"]})
    return {
        "count": len(tasks),
        "verdicts": verdicts,
        "failures": failures,
        "tasks": tasks,
    }


def main(argv):
    directory = argv[1] if len(argv) > 1 else "./receipts"
    summary = collect(directory)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 1 if summary["failures"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
