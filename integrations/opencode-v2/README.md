# OpenCode V2 plugin

Add to the `plugins` array in `opencode.jsonc` (V2 plural key; the V1
`plugin` key and V1 `mcpServers` shape are not supported in V2, and this
plugin bundles no MCP server — any future MCP config uses the nested
V2 `mcp.servers` shape):

```jsonc
"plugins": [
  { "package": "file:///path/to/super-agency/integrations/opencode-v2", "options": {} }
]
```

A plain string entry naming the same local path also works where the host
accepts package strings. The plugin registers the `super-agency` skill via
`ctx.skill.transform` (never replacing a host-owned skill) and a `context`
hook via `ctx.session.hook`. On each user turn the hook sends the latest
text to `super-agency batch` over stdin and appends a short expert brief
(at most 1200 characters) to `event.system`. The brief names the matched
specialist, source path and catalog digest. It is advisory only and grants
no tool, delegation or model authority.

Binary lookup checks `SUPER_AGENCY_BIN` / `SUPER_AGENCY_PATH`, then PATH,
then the checkout root. If no binary exists, a Go build starts in the
background; requests pass through until it finishes. Set
`SUPER_AGENCY_OFF=1` to disable all registrations. Invalid output,
ambiguous matches, oversized input, timeouts (750 ms) and missing
executables leave the request unchanged.

Per-session cache keeps up to 64 message digests and briefs for one minute.
No task text is written to disk.

```sh
node --test integrations/opencode-v2/index.test.js
```
