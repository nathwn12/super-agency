# Stranger-first install

A first-time user on a clean install must succeed blind from these
steps (ledger b/h). No step may name a path that exists only on the
author's machine.

1. Install Node.js 22 (https://nodejs.org).
2. Clone the repository and enter its root folder.
3. Run the named local gate: `npm test`
4. Run the release invariant check: `npm run check-release-invariant`
5. Start the app per the root `README.md`.

Record one clean-install spot check here after you run steps 1 to 5 on
a machine that has never seen this repository:

- Date:
- Machine:
- Result: pass / fail (quote the failing step on fail)
