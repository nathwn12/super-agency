# Adapter: codex

Official install commands for all hosts: [README.md — Install](../README.md#install).

Topics: [Install and index](../README.md#topics) · [operator protocol](../SUPER-AGENCY.md) · [skill contract](../SKILL.md) · [Muse adapter](muse.md) · [OpenCode adapter](opencode.md) · [Codex adapter](codex.md) · [OpenCode V2 plugin](../integrations/opencode-v2/) · [Muse package](../muse-plugin/) · [marketplace catalog](../marketplace.json).

Thin mapping from lean concepts onto flags observed in this host's help output.
Anything not quoted below is UNVERIFIED. No flag name appears here unless a
quoted help line names it.

## Presence and version

- Present: yes.
- Source (`Get-Command codex`): `C:\Users\nathan\scoop\shims\codex.exe` (Name `codex.exe`).
- Version command: `codex --version`
- Version output: `codex-cli 0.180.0`

## Spawn-related flags observed

Source command for every quote in this section: `codex --help`, unless noted.

- Headless run: `exec              Run Codex non-interactively [aliases: e]`
- Agent/session centre: `agents            Open the agent command center to browse and switch sessions`
- Model: `-m, --model <MODEL>` / `Model the agent should use`
- Resume: `resume            Resume a previous interactive session (picker by default; use --last to continue the most recent)`
- Fork: `fork              Fork a previous interactive session (picker by default; use --last to fork the most recent)`
- Worktree: `--worktree` / `Run the session in a new managed Git worktree`
- Working root: `-C, --cd <DIR>` / `Tell the agent to use the specified directory as its working root`

Source command: `codex exec --help`.

- Subagents on/off: `--subagents` / `Enable subagent tools by default for a new local thread.` and `--no-subagents` / `Disable subagent tools by default for a new local thread.`
- Effort: `--effort <LEVEL>` / `Reasoning effort for the conversation (for example, high). Cloud saves it on the thread`
- Model: `-m, --model <MODEL>` / `Model the agent should use`
- Machine-readable events: `--json` / `Print events to stdout as JSONL`
- Last-message file: `-o, --output-last-message <FILE>` / `Specifies file where the last message from the agent should be written`
- Output shape: `--output-schema <FILE>` / `Path to a JSON Schema file describing the model's final response shape. Not supported with review`
- Ephemeral session: `--ephemeral` / `Run without persisting session files to disk`
- Sandbox modes: `[possible values: read-only, workspace-write, danger-full-access]`
- Resume in exec: `resume  Resume a previous session by id or pick the most recent with --last`

Source command: `codex agents --help`.

- Its help describes it only as: `Open the agent command center to browse and switch sessions`. No spawn flag appears in that help.

## Proposed mapping (lean concept -> observed surface)

| Lean concept | Codex surface | Status |
|---|---|---|
| Spawn a worker (headless) | `codex exec [OPTIONS] [PROMPT]` | Observed subcommand |
| Enable this child's subagent tools | `codex exec --subagents` | Observed flag |
| Lead / manager / worker role split | No role/agent-definition flag observed in probed help | UNVERIFIED / absent in help |
| Model per child (harness mechanics only; no doctrine tier mandate) | `-m, --model <MODEL>` on `codex exec` | Observed flag |
| Effort flag (harness mechanics only; no doctrine tier or pin mandate) | `--effort <LEVEL>` on `codex exec` | Observed flag |
| Isolated writer workspace | `--worktree` (new managed Git worktree) | Observed flag |
| Wait / poll for children | `resume` / `fork` by id in exec help; no wait flag observed | UNVERIFIED / absent in help |
| Receipt | `--json` JSONL events, plus `-o, --output-last-message <FILE>` | Observed flags |
| Receipt shape | `--output-schema <FILE>` | Observed flag |

## Portable plugin skeleton (UNVERIFIED, no live smoke yet)

The repo root `plugin.json` is a portable-plugin skeleton only: it names the
package and its `SKILL.md`. It declares no MCP servers, no hooks, and writes
no trust state. Codex plugin discovery (root `plugin.json` vs the
`.codex-plugin/plugin.json` fallback) and any hook review via `/hooks` are
UNVERIFIED until a live host smoke passes. The supported Codex path remains
the TOML conversion above plus the `adapters.py codex` instruction block.

## UNVERIFIED

- No spawn-a-child command, role-definition flag, wait flag, or cancellation flag appears in `codex --help`, `codex exec --help`, or `codex agents --help`.
- The `agents` command centre is described as browse/switch only. Do not treat it as a spawn surface.
- Whether `--subagents` changes tool availability for that thread beyond the quoted help sentence is not stated in probed help.
- Timeout, queue-full, and completion-signal behaviour appear in no probed help output.
