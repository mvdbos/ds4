# Agent Instructions

Read `AGENT.md` before changing this repository.

`my-changes` is the long-lived patch branch. When syncing upstream changes,
fetch `origin` and rebase `my-changes` onto `origin/main`; keep local patch
commits above upstream instead of merging `origin/main` into this branch.

## Local Server Scripts

Use the PID-file-backed scripts in `~/.bin` instead of launching unmanaged
server processes:

- `ds4-start` starts the default DS4 server. Configure it with `DS4_*`
  environment variables; use `DS4_EXTRA_ARGS` for additional server flags.
- `ds4-q38fn-start` starts the Qwen3.8 Flash Next server with its vision model
  and optional MTP.
- `ds4-stop` gracefully stops both managed variants, then force-stops either
  process if it does not exit promptly.
- `ds4-monitor [ds4|q38fn]` follows the corresponding server log and displays
  live prefill, generation, cache, context, and tool-call metrics. With no
  argument it detects the running variant from its PID file.
