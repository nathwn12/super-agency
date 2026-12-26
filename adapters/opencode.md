# Adapter: opencode

Official OpenCode V2 install commands: [README.md — Install](../README.md#install).

Topics: [Install and index](../README.md#topics) · [operator protocol](../SUPER-AGENCY.md) · [skill contract](../SKILL.md) · [Muse adapter](muse.md) · [OpenCode adapter](opencode.md) · [Codex adapter](codex.md) · [OpenCode V2 plugin](../integrations/opencode-v2/) · [Muse package](../muse-plugin/) · [marketplace catalog](../marketplace.json).

Thin mapping from lean concepts onto flags observed in this host's help output.
Anything not quoted below is UNVERIFIED. No flag name appears here unless a
quoted help line names it.

## Presence and version

- Present: yes.
- Source (`Get-Command opencode`): `C:\Users\nathan\scoop\persist\bun\bin\opencode.exe` (Name `opencode.exe`).
- Version command: `opencode --version`
- Version output: `opencode v2.6.7`

## Spawn-related flags observed

Source command for every quote in this section: `opencode --help`, unless noted.

- Headless-style run: `run                Run OpenCode with a message`
- Session management: `session            Manage sessions`
- Continue last: `--continue, -c          Continue the last session`
- Session select/create: `--session, -s string    Session ID to continue, or to create if it does not exist`
- Prompt: `--prompt, -p string     Prompt to use`
- Server modes: `--standalone            Run with a private server instead of the background service` and `--server string         Connect to a server URL instead of the background service`
- Auto-approve: `--auto                  Auto-approve permissions that are not explicitly denied`
- Model list: `models             List all available models`

Source command: `opencode run --help`.

- Agent select: `--agent string            Agent to use`
- Model select: `--model, -m string        Model to use in the format provider/model#variant`
- Output format: `--format choice           Output format (choices: default, json)`
- Worktree: `--worktree, -w [=name]    Start a new session in a new git worktree, optionally with this name`
- Fork session: `--fork                    Fork the session before continuing`
- Session title: `--title string            Session title`
- Scripted runs: `--archived                Create the session archived so it stays out of session lists (useful for scripted or CI runs)`
- Session select in run: `--session, -s string      Session ID to continue, or to create if it does not exist`

Source command: `opencode session --help`.

- `list      List top-level sessions in the current project, newest first`
- `export    Export session data as JSON`
- `delete    Delete a session and its child sessions`

## Proposed mapping (lean concept -> observed surface)

| Lean concept | OpenCode surface | Status |
|---|---|---|
| Spawn a worker (one message) | `opencode run [flags] [<message...>]` | Observed subcommand |
| Lead / manager / worker role split | `--agent string` on `opencode run` (agent definitions not in help) | Partial; see UNVERIFIED |
| Model per child (harness mechanics only; no doctrine tier mandate) | `--model, -m string` on `opencode run` | Observed flag |
| Effort flag (harness mechanics only; no doctrine tier or pin mandate) | No effort flag observed in probed help | UNVERIFIED / absent in help |
| Isolated writer workspace | `--worktree, -w [=name]` on `opencode run` | Observed flag |
| Wait / poll for children | `opencode session list` (lists top-level sessions) | Partial; see UNVERIFIED |
| Receipt | `--format json` on `opencode run`; `opencode session export` exports session data as JSON | Observed flags |
| Receipt file | No output-file flag observed in probed help | UNVERIFIED / absent in help |

## UNVERIFIED

- No `spawn`, `subagent`, `wait`, or effort flag appears in `opencode --help`, `opencode run --help`, or `opencode session --help`.
- Where agent definitions for `--agent` come from, and what values are valid, is not stated in probed help.
- Whether `--format json` emits a receipt-shaped final answer is not stated in probed help. Its help names only the output-format choice.
- Completion signalling, timeout, cancellation, and queue-full behaviour appear in no probed help output.
- The word `child` in `Delete a session and its child sessions` is quoted from help only. It does not by itself prove a subagent spawn surface.
