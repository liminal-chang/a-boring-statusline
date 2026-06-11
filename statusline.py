#!/usr/bin/env python3
"""Claude Code statusline — reads the session JSON from stdin and prints one
adaptive, color-coded status line. All data comes from Claude Code's native
payload (no API calls, no transcript parsing); git branch is the only piece
shelled out for."""

import json
import os
import re
import subprocess
import sys
from datetime import datetime

# ── palette ──────────────────────────────────────────────────────────────────
RESET = "\033[0m"
C = {
    "model":   "\033[38;5;214m",  # orange
    "dir":     "\033[38;5;245m",  # gray
    "git_ok":  "\033[38;5;71m",   # green
    "git_dirty": "\033[38;5;179m",# amber
    "ctx":     "\033[38;5;110m",  # blue
    "think":   "\033[38;5;80m",   # cyan
    "effort":  "\033[38;5;221m",  # yellow
    "cost":    "\033[38;5;250m",  # near-white
    "dim":     "\033[38;5;240m",  # separators / faint
    "green":   "\033[38;5;71m",
    "yellow":  "\033[38;5;179m",
    "red":     "\033[38;5;167m",
    "extra":   "\033[38;5;108m",  # muted green for extras
}
SEP = f"{C['dim']} │ {RESET}"
ANSI_RE = re.compile(r"\033\[[0-9;]*m")


def col(s, code):
    return f"{code}{s}{RESET}"


def visible_len(s):
    return len(ANSI_RE.sub("", s))


def humanize(n):
    """69000 -> 69k, 1000000 -> 1.0m"""
    try:
        n = int(n)
    except (TypeError, ValueError):
        return "?"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}m"
    if n >= 1_000:
        return f"{round(n / 1000)}k"
    return str(n)


def pct_color(pct):
    if pct >= 80:
        return C["red"]
    if pct >= 50:
        return C["yellow"]
    return C["green"]


def bar(pct, width=8):
    try:
        pct = max(0.0, min(100.0, float(pct)))
    except (TypeError, ValueError):
        pct = 0.0
    filled = round(pct / 100 * width)
    body = "▓" * filled + "░" * (width - filled)
    return col(body, pct_color(pct))


def fmt_reset(epoch):
    """Unix epoch -> '6:29pm' (today) or 'jun 12, 12:59am' (other day)."""
    try:
        dt = datetime.fromtimestamp(int(epoch))
    except (TypeError, ValueError, OSError):
        return None
    now = datetime.now()
    t = dt.strftime("%-I:%M%p").lower()
    if dt.date() == now.date():
        return t
    return f"{dt.strftime('%b').lower()} {dt.day}, {t}"


def git_segment(cwd, data):
    """Return a rendered git segment or None when cwd isn't a repo."""
    def run(args):
        try:
            r = subprocess.run(
                ["git", "-C", cwd] + args,
                capture_output=True, text=True, timeout=0.4,
            )
            return r.stdout.strip() if r.returncode == 0 else None
        except (OSError, subprocess.SubprocessError):
            return None

    branch = run(["rev-parse", "--abbrev-ref", "HEAD"])
    if not branch:
        return None
    if branch == "HEAD":  # detached
        short = run(["rev-parse", "--short", "HEAD"])
        branch = f"({short})" if short else "(detached)"

    # prefer the worktree label when Claude Code reports one
    wt = (data.get("workspace") or {}).get("git_worktree")
    label = wt or branch

    dirty = run(["status", "--porcelain"])
    mark, mcol = ("✓", C["git_ok"]) if not dirty else ("●", C["git_dirty"])

    ahead = behind = "0"
    counts = run(["rev-list", "--left-right", "--count", "@{upstream}...HEAD"])
    if counts and "\t" in counts:
        behind, ahead = counts.split("\t")[:2]
    track = ""
    if ahead and ahead != "0":
        track += col(f" ↑{ahead}", C["git_ok"])
    if behind and behind != "0":
        track += col(f" ↓{behind}", C["red"])

    return f"{mcol}⎇ {label} {mark}{RESET}{track}"


def build(data):
    """Return segments in image display order as (drop_priority, rendered).

    Display order matches the reference image; drop_priority controls which
    segments are shed first when the terminal is too narrow (lower = dropped
    first). The two are intentionally independent."""
    segs = []
    ws = data.get("workspace") or {}
    cwd = ws.get("current_dir") or data.get("cwd") or os.getcwd()

    def add(prio, rendered):
        segs.append((prio, rendered))

    # model (+ context-window size tag)
    model = (data.get("model") or {}).get("display_name") or "Claude"
    cw = data.get("context_window") or {}
    size = cw.get("context_window_size")
    # display_name may already carry a "(1M context)"-style tag — don't double it
    if "context" not in model.lower():
        if size and int(size) >= 1_000_000:
            model += " (1M context)"
        elif size and int(size) > 200_000:
            model += f" ({humanize(size)})"
    add(100, col(model, C["model"]))

    # directory
    base = os.path.basename(cwd.rstrip("/")) or cwd
    add(60, col(base, C["dir"]))

    # git
    g = git_segment(cwd, data)
    if g:
        add(80, g)

    # context usage bar
    used = cw.get("used_percentage")
    tin = cw.get("total_input_tokens")
    if used is not None and size:
        b = bar(used, 8)
        txt = col(f"{humanize(tin)}/{humanize(size)} {round(used)}%", C["ctx"])
        add(90, f"{b} {txt}")

    # thinking
    if (data.get("thinking") or {}).get("enabled"):
        add(45, col("◇ thinking", C["think"]))

    # effort
    effort = (data.get("effort") or {}).get("level")
    if effort:
        add(50, col(f"⚡ {effort}", C["effort"]))

    # cost
    cost = (data.get("cost") or {}).get("total_cost_usd")
    if cost is not None:
        add(70, col(f"${float(cost):.2f}", C["cost"]))

    # rate limits (5h then 7d)
    rl = data.get("rate_limits") or {}
    for key, label, prio in (("five_hour", "5h", 55), ("seven_day", "7d", 30)):
        w = rl.get(key) or {}
        p = w.get("used_percentage")
        if p is None:
            continue
        piece = f"{col(label, C['dim'])} {bar(p, 5)} {col(f'{round(p)}%', pct_color(p))}"
        reset = fmt_reset(w.get("resets_at"))
        if reset:
            piece += col(f" ↻ {reset}", C["dim"])
        add(prio, piece)

    # extras (lowest priority) — lines changed, PR, session name
    cobj = data.get("cost") or {}
    a, rm = cobj.get("total_lines_added"), cobj.get("total_lines_removed")
    if a or rm:
        add(20, col(f"+{a or 0}/-{rm or 0}", C["extra"]))

    pr = data.get("pr") or {}
    if pr.get("number"):
        state = pr.get("review_state")
        txt = f"PR #{pr['number']}" + (f" {state}" if state else "")
        add(18, col(txt, C["extra"]))

    name = data.get("session_name")
    if name:
        add(15, col(f"⌗ {name}", C["dim"]))

    return segs


def render(data):
    segs = build(data)  # in display order
    # leave a small margin so the host never has to truncate with '…'
    cols = max(20, int(os.environ.get("COLUMNS") or 200) - 1)
    sep_w = visible_len(SEP)

    lines, cur, cur_w = [], [], 0
    for _, seg in segs:
        w = visible_len(seg)
        add_w = (sep_w if cur else 0) + w
        if cur and cur_w + add_w > cols:  # wrap to the next line
            lines.append(SEP.join(cur))
            cur, cur_w = [], 0
            add_w = w
        cur.append(seg)
        cur_w += add_w
    if cur:
        lines.append(SEP.join(cur))
    return "\n".join(lines)


def main():
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        print("")
        return
    try:
        sys.stdout.write(render(data))
    except Exception:
        # never crash the host statusline — degrade to model + dir
        ws = (data.get("workspace") or {})
        cwd = ws.get("current_dir") or data.get("cwd") or ""
        model = (data.get("model") or {}).get("display_name") or "Claude"
        base = os.path.basename(cwd.rstrip("/"))
        sys.stdout.write(f"{model}" + (f" │ {base}" if base else ""))


if __name__ == "__main__":
    main()
