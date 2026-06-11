# a-boring-statusline

A single-line (well — it wraps) status bar for [Claude Code](https://claude.com/claude-code) that just tells you what's going on. No API polling, no `jq`, no `curl`, no keychain access. It reads everything Claude Code already hands it and prints a line.

It's boring on purpose. That's the feature.

![a-boring-statusline](docs/screenshot.png)

```
Opus 4.8 (1M context) │ dev │ ⎇ main ✓ │ ▓░░░░░░░ 61k/1.0m 6% │ ◇ thinking │ ⚡ high │ $1.90 │ 5h ▓▓░░░ 48% ↻ 6:30pm │ 7d ▓░░░░ 21% ↻ jun 12, 1:00am │ +382/-40
```

## What it shows

In left-to-right order (each segment appears only when the data exists):

| Segment | Example | Source |
| --- | --- | --- |
| Model + context size | `Opus 4.8 (1M context)` | `model.display_name`, `context_window.context_window_size` |
| Directory | `dev` | `workspace.current_dir` |
| Git branch + state | `⎇ main ✓` (clean) / `●` (dirty) / `↑2 ↓1` | local `git` |
| Context usage bar | `▓░░░░░░░ 61k/1.0m 6%` | `context_window.*` |
| Thinking | `◇ thinking` | `thinking.enabled` |
| Reasoning effort | `⚡ high` | `effort.level` |
| Session cost | `$1.90` | `cost.total_cost_usd` |
| 5-hour rate limit | `5h ▓▓░░░ 48% ↻ 6:30pm` | `rate_limits.five_hour` |
| 7-day rate limit | `7d ▓░░░░ 21% ↻ jun 12, 1:00am` | `rate_limits.seven_day` |
| Lines changed | `+382/-40` | `cost.total_lines_added/removed` |
| PR / session name | `PR #1234 pending` / `⌗ my-session` | `pr.*`, `session_name` |

Bars are color-graded green → amber → red as usage climbs. When the line is wider than your terminal it **wraps onto the next line** instead of truncating, and it reflows when you resize.

## Why "boring"

Earlier Claude Code statuslines had to work for their data — fetching rate limits from the Anthropic API with OAuth tokens, caching them for an hour, and parsing the transcript file for token counts. Modern Claude Code (≥ 2.1.153) passes all of that to the statusline command directly on stdin, every render.

So this script:

- **Makes zero API calls** and consumes **zero tokens** — it only reads the JSON it's given.
- Never shows stale rate limits (no 1-hour cache to go out of date).
- Has **no dependencies** beyond `python3` and `git`. No `jq`, no `curl`.
- Can't crash your statusline — any error degrades to just `model │ dir`.

## Requirements

- **Claude Code ≥ 2.1.153** (for live `COLUMNS` width + the native `context_window` / `rate_limits` / `effort` fields)
- **python3** (3.8+)
- **git** (optional — the git segment just hides itself outside a repo)

> Rate-limit segments appear only for Claude.ai Pro/Max subscribers, and only after the first API response of a session.

## Install (manual)

1. Download the script:

   ```bash
   curl -o ~/.claude/statusline.py \
     https://raw.githubusercontent.com/liminal-chang/a-boring-statusline/main/statusline.py
   chmod +x ~/.claude/statusline.py
   ```

2. Add this to `~/.claude/settings.json` (merge it in — keep your existing keys like `theme`):

   ```json
   {
     "statusLine": {
       "type": "command",
       "command": "~/.claude/statusline.py",
       "padding": 0,
       "refreshInterval": 3
     }
   }
   ```

   `refreshInterval` is optional — it just lets the line reflow a few seconds after a terminal resize without you sending a message. Remove it if you'd rather it only update on activity. It does **not** cause any API calls; it just re-runs the local script.

3. Start a new session (or send a message) and it appears at the bottom.

## Install (let Claude do it)

Paste this into Claude Code:

> Install the statusline from https://github.com/liminal-chang/a-boring-statusline into my Claude Code setup:
> 1. Download `statusline.py` from that repo to `~/.claude/statusline.py` and make it executable.
> 2. Merge the `statusLine` block from the repo's README into `~/.claude/settings.json`, **preserving** my existing settings. If I already have a `statusLine` configured, replace just that block with this one.
> 3. Verify it works by piping a small sample JSON payload to the script and confirming it renders without errors.

## Try it without installing

```bash
echo '{"workspace":{"current_dir":"/tmp/demo"},"model":{"display_name":"Opus 4.8 (1M context)"},"context_window":{"total_input_tokens":61000,"context_window_size":1000000,"used_percentage":6},"thinking":{"enabled":true},"effort":{"level":"high"},"cost":{"total_cost_usd":1.90,"total_lines_added":382,"total_lines_removed":40},"rate_limits":{"five_hour":{"used_percentage":48,"resets_at":9999999999},"seven_day":{"used_percentage":21,"resets_at":9999999999}}}' | COLUMNS=120 python3 statusline.py
```

## Customizing

Everything tweakable lives near the top of `statusline.py`:

- **Colors** — the `C = { ... }` dict (256-color ANSI codes). Change a value, change a segment's color.
- **Bar width** — the `width=` argument to `bar()` (8 for context, 5 for rate limits).
- **Which segments / order** — the `build()` function adds segments in display order; each gets a *drop priority* that decides what's shed first on a narrow terminal.

## License

MIT — see [LICENSE](LICENSE).
