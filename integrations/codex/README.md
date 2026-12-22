# Codex Integration

Converts all Agency agents into Codex custom agent TOML files. Each source
agent becomes one standalone `.toml` file containing the minimal Codex-required
fields: `name`, `description`, and `developer_instructions`.

Codex loads these files natively — there is no conversion at runtime, no
prompt hook, and no automatic routing adapter for Codex. Fleet guidance for
Codex lives in `AGENTS.md` (see [Automatic Routing](#automatic-routing-no-hook)).

## Installation

### Prerequisites

- [Codex](https://developers.openai.com/codex/overview) installed

### Convert And Install

```bash
# Generate integration files (required on fresh clone)
./scripts/convert.sh --tool codex

# Install agents
./scripts/install.sh --tool codex
```

This copies generated agent files to `~/.codex/agents/`.

## Generated Format

Each generated file lives in:

```text
integrations/codex/agents/<slug>.toml
```

The mapping is intentionally minimal:

- `name` is copied from the source frontmatter unchanged
- `description` is copied from the source frontmatter unchanged
- `developer_instructions` contains the full Markdown body unchanged

Source-only metadata such as `color`, `emoji`, `vibe`, and other unsupported
frontmatter fields are omitted.

## Usage

After installation, reference the custom agent by name in Codex:

```text
Use the Frontend Developer agent to review this component.
```

Codex uses the `name` field inside the TOML file as the source of truth, so the
generated filename slug is only for filesystem safety.

## Automatic Routing (No Hook)

Codex is a certified first-party host. It uses no prompt hook. Automatic
routing comes from two native parts. The TOML agents above give named
specialists. An instruction block in `AGENTS.md` tells the model when to
pick one. Generate that block with:

```bash
python -I -B adapters.py codex
```

Merge the block into `AGENTS.md` without changing other permissions or
model choice. Pass `--entry` for a different checkout. Count the lead and
all reservations against the confirmed limit, at most 32 by default.
The model still decides team size. It may apply the expertise inline.
Simple lookups get no hint. A prompt that refuses
delegation downgrades guidance to inline mode. The block grants no
authority. Codex permissions still decide what may run.

Super Agency names the specialist. Tinypowers names the workflow.
Keep the combined hint to ten short checks at most.

## Regenerate

After modifying source agents:

```bash
./scripts/convert.sh --tool codex
./scripts/install.sh --tool codex
```

## Troubleshooting

### Codex integration not found

Generate the Codex artifacts before installing:

```bash
./scripts/convert.sh --tool codex
```

### Codex not detected

Make sure `codex` is in your PATH, or that `~/.codex/` already exists:

```bash
which codex
codex --help
```
