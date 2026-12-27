# OpenCode V2 plugin

Add to `plugins` in `opencode.jsonc`:

```jsonc
"file:///path/to/super-agency/integrations/opencode-v2"
```

The plugin registers the `super-agency` skill and a `context` hook. On each user turn the hook sends the latest text to `super-agency batch` over stdin and appends a short expert brief (at most 1200 characters) to `event.system`. The brief names the matched specialist, source path and catalog digest. It is advisory only and grants no tool, delegation or model authority.

Binary lookup checks `SUPER_AGENCY_BIN` / `SUPER_AGENCY_PATH`, the checkout root, then PATH. If no binary exists, a Go build starts in the background; requests pass through until it finishes. Set `SUPER_AGENCY_OFF=1` to disable all registrations. Invalid output, ambiguous matches, oversized input, timeouts (750 ms) and missing executables leave the request unchanged.

Per-session cache keeps up to 64 message digests and briefs for one minute. No task text is written to disk.

```sh
node --test integrations/opencode-v2/index.test.js
```
