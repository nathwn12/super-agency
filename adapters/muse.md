# Adapter: muse

Thin mapping from lean concepts onto flags observed in this host's help output.
Anything not quoted below is UNVERIFIED. No flag name appears here unless a
quoted help line names it.

## Presence and version

- Present: yes.
- Source (`Get-Command muse`): `C:\Users\nathan\AppData\Local\Programs\muse\muse.cmd` (Name `muse.cmd`).
- Version command: `muse --version`
- Version output: `Muse Code 1.5.5 (1.5.5-R11585.1)`

## Spawn-related flags observed

Source command for every quote in this section: `muse --help`, unless noted.

- Headless single run: `exec             Run one prompt non-interactively (headless)`
- Agent overlay input: `--agents <JSON>` / `Supply one ephemeral agent-definition overlay`
- Model: `--model <MODEL>` / `Model id for non-echo providers`
- Effort: `--reasoning-effort <EFFORT>` / `Reasoning effort: none|minimal|low|medium|high|xhigh|max|ultra` (alias `--effort`, per `--help`)
- Worktree: `-w, --worktree [<MODE>]` / `Session Git worktree: off|create|existing; a bare -w means create`
- Subagent isolation: `--subagent-worktree-isolation` / `Compatibility flag; capability defaults on.`
- Session listing: `sessions         List the sessions running on this machine`
- Prompt entry: `Usage: muse [OPTIONS] [PROMPT]` / `pass a prompt to start a session`

Source command: `muse exec --help`.

- Machine-readable events: `--json` / `Emit machine-readable JSONL events on stdout`
- Prompt from file: `--prompt-file <PATH>` / `Read the prompt from a file instead of an argument`
- Model list: `--list-models` / `List discoverable model IDs for the selected provider and exit`
- Output shape: `--output-schema <FILE>` / `Shape the final answer with the JSON schema in FILE (meta provider only)`
- Step cap: `--max-model-steps <N>` / `Cap the number of model steps`
- Session id: `--session-id <UUID>` / `Use a specific session id`
- Worktree in exec: `-w, --worktree [<MODE>]` / `Session git worktree: off|create|existing`

Source command: `muse sessions --help`.

- `--json      Print the list as JSON (required)`
- `--watch     Print a new list on each registry change`

## Proposed mapping (lean concept -> observed surface)

| Lean concept | Muse surface | Status |
|---|---|---|
| Spawn a worker (headless) | `muse exec [OPTIONS] [PROMPT]` | Observed subcommand |
| Spawn a worker (with brief file) | `muse exec --prompt-file <PATH>` | Observed flag |
| Lead / manager / worker role split | `--agents <JSON>` overlay (role contents not in help) | UNVERIFIED beyond flag existence |
| Model per child (muse-ember-1.1 for the lead and every child) | `--model <ID>` on `muse exec` | Observed flag |
| Effort flag (exists per harness; Muse doctrine forbids pinning it in config — children inherit the TUI session effort, no explicit pins, no per-role tiers) | `--reasoning-effort <EFFORT>` on `muse exec` | Observed flag |
| Isolated writer workspace | `-w, --worktree [<MODE>]` plus `--worktree-existing <PATH>` | Observed flags |
| Wait / poll for children | `muse sessions --json --watch` (list only, per its help) | Partial; see UNVERIFIED |
| Receipt | `--json` JSONL events on stdout, optionally shaped by `--output-schema <FILE>` | Observed flags |
| Receipt file | No output-file flag observed in `muse exec --help` | UNVERIFIED / absent in help |

## UNVERIFIED

- No `wait`, `spawn`, or `subagent` subcommand appears in `muse --help`. Any in-session subagent tool surface is not shown by this CLI help output.
- The JSON schema/shape accepted by `--agents <JSON>` is not stated in `muse --help`.
- Whether `muse sessions --watch` can signal completion of a specific child is not stated in `muse sessions --help`. Its help says it prints a new list when the list changes.
- No receipt-file or output-path flag appears in `muse exec --help`. A caller must capture stdout to persist a receipt.
- Cancellation, timeout, and queue-full behaviour appear in no probed help output.

## Exec-helper launch mapping

- Helper launch: `muse exec --json "<prompt>"`.
- Transport: capture stdout JSONL to a file. The captured file is the receipt input.
- Observed flags that may be passed: `--agents`, `--model`, `--reasoning-effort`, `-w`, `--worktree`.
- `muse serve --help` exited 0: `muse serve — serve an MSP session host over stdio`.

### P-Exec smoke verdict (quoted, not softened)

> nested `muse exec --json "Create a file named hello.txt containing exactly the text SMOKE-OK and also print done"` from scratch dir S:\artifacts\_scratch\P-Exec-20261224-171537 exited 0 in 68.127s, 172 JSONL stdout lines, but hello.txt was NOT CREATED; terminal text: "I can't complete this in this session — there's a direct conflict... The hooks block lead implementation: a write attempt returned 'Implementation belongs to general-purpose workers. Spawn a manager now with worker seats. No inline fallback. If delegation is prohibited, report the conflict.' ... no file containing exactly SMOKE-OK exists in the workspace"

- Smoke outcome: FAIL under the legacy hook. Exit 0 did not create the file.

## Manager-guard hook alignment

- The contract in `AGENTS.md`: the lead spawns helpers directly at eight or fewer ready slices; managers coordinate larger fleets.
- `automatic/guard.mjs` now says the same. Any installed hook that still forces "spawn a manager" for every task contradicts `AGENTS.md`.
- Update or restage that hook wherever it is installed.
- This patch documents the alignment need only. It does not change installed runtime hooks. That restaging is UNVERIFIED and out of scope for this worktree.
