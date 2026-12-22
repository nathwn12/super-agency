# Claude Code Integration

The Agency was built for Claude Code. No conversion needed — agents work
natively with the existing `.md` + YAML frontmatter format.

## Install

```bash
# Copy all agents to your Claude Code agents directory
./scripts/install.sh --tool claude-code

# Or manually copy a category
cp engineering/*.md ~/.claude/agents/
```

## Automatic Routing Plugin

Claude Code is a certified first-party host. The automatic plugin adds
specialist hints before the model answers. It does not replace the
agent files above. You need Node installed. The Muse adapter needs
Node for the same reason. Stage the plugin into a dedicated
`super-agency` directory:

```bash
python -I -B automatic/stage.py claude DEST
```

Staging writes `.claude-plugin/plugin.json` and `hooks/hooks.json` in
DEST. The hooks file registers a `UserPromptSubmit` command hook. The
hook runs `claude.mjs` with Node. It emits specialist guidance as
`additionalContext`. It prints nothing when no hint applies. Install
the staged directory as a Claude Code plugin. Approve the hook when
Claude Code asks. Restage after each update.

The hook stays silent in these cases:

- Simple lookups and definitions get no hint.
- Small fixes with no specialist match get no hint.
- A prompt that refuses delegation gets no team hint.
- Prompts inside a worker session get no hint.
- A prompt that already carries the Super Agency marker gets no hint.

An explicit no-delegation request downgrades guidance to inline mode.
The hint grants no authority. Claude Code permissions still decide
what may run.

## Activate an Agent

In any Claude Code session, reference an agent by name:

```
Activate Frontend Developer and help me build a React component.
```

```
Use the Reality Checker agent to verify this feature is production-ready.
```

## Agent Directory

Agents are organized into divisions. See the [main README](../../README.md) for
the full Agency roster.
