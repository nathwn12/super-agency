# Super Agency — lean contract

Read house rules by reference before work: `%USERPROFILE%\.config\super-agency\HOUSE-RULES.md`.

## Roles

- Lead (Super-Agent): owns scope, integration, and verification.
- Manager: coordinates a larger fleet and spawns helpers — one manager per eight ready slices, within capacity 30.
- Helper (general-purpose worker): executes one slice and returns one receipt. Only helpers edit or run shell commands.
- No manager is needed at eight or fewer ready slices. The lead spawns helpers directly then.
- Helpers never spawn. A helper returns any needed split to the lead (or its manager).

## Spawn and waves

- Batch every ready spawn in one wave. At eight or fewer ready slices the lead spawns helpers directly; past eight, managers coordinate the fleet (agency.py capacity 30, managers per eight ready slices).
- Count the lead, managers, helpers and reservations against 30 or a smaller live limit.
- Deliveries wake waits. Don't poll on a fixed short timeout.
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
