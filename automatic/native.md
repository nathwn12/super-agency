# Native host integrations

[Audit inventory](sources.md) covers the Muse Code pages, related cookbooks and OpenCode V2 documentation.
The common router selects checks locally. Neither adapter grants access, changes model defaults or starts workers on its own.

## Muse Code

[Workflows](https://dev.meta.ai/docs/muse-code/workflows) run in the background with progress phases, pause and recovery.
The workflow engine and rollout must both be available. Check the Workflows setting before use.
On this installation, auto selection and native delegation were already enabled.
Install the staged Muse adapter as described in SUPER-AGENCY.md. From the Super Agency checkout run:

```sh
muse workflows save sa-work --from automatic/sa-work.js --scope user
muse workflows save sa-plan --from automatic/sa-plan.js --scope user
muse workflows list
```

Restart the session. Check the user entry is selected. A project can shadow it.
The hook requests sa-work for teams and independent deliverables after checking the user script digest.
The model must issue Workflow. Check actual child receipts before claiming dispatch.
If shadowed, untrusted, unavailable or short on seats, report the blocker. Never silently substitute inline work.
Supply independent jobs with id, task and optional exclusive workspace-relative writes plus reserved seats.
Use read-only results for shared files. The lead integrates and verifies before scheduling dependent work.
The 32-seat budget includes the lead. Native concurrency can be lower. sa-plan is optional advice only.

Ask Muse to review the next wave with sa-plan. Supply a jobs array with unique id strings,
optional after IDs, canonical writes domains shared across jobs and state pending, running, failed or passed.
Passed jobs require nonempty evidence. Set reserved to the count of seats already occupied or
reserved outside this job list, excluding the lead. Include other workflows and uncertain launches.
Use opaque IDs and resource labels. Do not send private evidence to reviewers.
The script computes eligibility and uses one Ember 1.1 MAX child to review the schedule.
Read-only is a task instruction. Use host permissions for enforcement.
Review the evidence independently before dispatch. The script never executes the proposed jobs.

The local workflow limit is CPU-derived and capped at 16 active children.
The tested host reported 14. A workflow can admit up to 1,000 child calls over its lifetime.
Never multiply the cap by workflow count. Coordinate reservations through one lead.
The shared fleet scheduler remains available for native manager teams within the 32-seat total.
Use /workflows to inspect progress instead of polling. Reconcile outstanding owners before recovery.
Use session messaging for explicit handoffs only. A peer cannot grant permissions.

## OpenCode V2

The [server plugin API](https://opencode.ai/docs/build/plugins/server/) provides three integrations.

- /sa-check followed by a task opens a preview of the relevant checks and failure modes. It sends a prompt to the active model, without requesting implementation.
- tools.sa_quality({task}) exposes the same lookup as a local Code Mode tool. It returns roles and checks without spawning or reading project files.
- During compaction of a routed root task, preserve outstanding checks, constraints and worker IDs. The native summarizer still owns the summary.

Existing warming, idle compaction, Code Mode, agent join and wait settings were retained.
Warming can use provider credits. Snapshot storage can contain sensitive files.
No extra provider, remote session sharing, external delivery or blanket approval is required.
The V1 compatibility transform continues to supply routing guidance only.

Run node automatic/test-native.mjs for deterministic tests. Workflow tests use a simulated reviewer.
Live checks used Muse Code 1.5.4 and OpenCode 2.6.7. A successful workflow preflight alone is insufficient.
