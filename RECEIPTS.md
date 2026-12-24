# Receipts and waves

## Wave rule

Spawn all ready slices in one wave together. Verify every receipt.
Start the next wave only after the prior wave verifies.

## Receipt schema (JSON)

One receipt is one JSON object:

```json
{
  "task_id": "W2-Core",
  "seat": "general-purpose",
  "verdict": "pass",
  "evidence": [
    {"pointer": "bin/collect.py", "command": "python bin/collect.py receipts/sample", "excerpt": "\"count\": 2"}
  ],
  "ts": "2026-12-24T00:00:00Z"
}
```

Required fields: `task_id`, `seat`, `verdict`, `evidence`, `ts`.
Each `evidence` item needs `pointer`, `command`, and `excerpt`.
`evidence` must hold at least one item. No pointer, no claim.

Verdict values in samples: `pass` and `fail`. Any non-empty string validates.

## Collect

```text
python bin/collect.py [receipts-dir]
```

Default dir: `./receipts`. Reads `.json` (one object) and `.jsonl`
(one object per line). Prints one JSON summary:

```json
{"count": 2, "verdicts": {"pass": 1, "fail": 1}, "failures": [], "tasks": [{"task_id": "sample-pass", "verdict": "pass"}]}
```

`count` counts valid receipts. `failures` lists malformed files or records
with file and error. Exit code is nonzero when `failures` is non-empty.

## Samples

- `receipts/sample/sample-pass.json`
- `receipts/sample/sample-fail.jsonl`

Run `python bin/collect.py receipts/sample` to demo the collector.
