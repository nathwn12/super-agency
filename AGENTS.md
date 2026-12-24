# Super Agency — lean contract

Read house rules by reference before work: `%USERPROFILE%\.config\super-agency\HOUSE-RULES.md`.

## Roles

- Lead (Super-Agent): owns scope, integration, and verification.
- Helper: executes one slice and returns one receipt.
- No manager role exists. The lead spawns helpers directly.
- Helpers never spawn. A helper returns any needed split to the lead.

## Spawn and waves

- Batch direct spawn up to 11 helpers in one wave.
- Past 11 helpers, spawn in waves of at most 11 helpers.
- Verify every receipt from a wave before the next wave starts.
- One writer per file. Writer slices are disjoint.

## Evidence and receipts

- No pointer, no claim. Quote decisive output. Name unverified items.
- Disk receipts follow `RECEIPTS.md`. Detail lives there, not here.
- Gate: `python bin/collect.py <receipts-dir>` must pass with zero failures.
- Measure size with `python bin/measure.py`.

## Model lock

- Model lock lives in `adapters/`. See `adapters/muse.md`.

## Git

- Make no commits and no pushes unless the user asks.
