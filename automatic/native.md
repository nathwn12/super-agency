# Native host integrations

[Audit inventory](sources.md) covers the Muse Code pages, related cookbooks and OpenCode V2 documentation.
The common router selects checks locally. Neither adapter grants access, changes model defaults or starts workers on its own.

## Muse Code

Install and approve both plugin hooks, super-agency:hook:route and super-agency:hook:guard.
The PreToolUse guard permits implementation tools only for identified general-purpose workers.
Leads and managers can inspect files, search, track tasks and coordinate. Delegate shell, edits and external actions.
A delegation opt-out leaves implementation blocked. The guard depends on Muse emitting the hook and honoring exit code 2.

Use a native manager for every implementation task. Managers spawn general-purpose workers. Lead Ember 1.1 MAX, all children HIGH. Never use Workflow. Count the lead and all reservations against 32. Keep subagent delegation automatic and workflow triggers explicit. For repeated HTTP 400 on long sessions, use /compact in the original interactive session and verify recall before resuming.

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
