#!/usr/bin/env python3
"""Summarise Claude Code activity from local session transcripts.

Reads ~/.claude/projects/**/*.jsonl (or $CLAUDE_CONFIG_DIR/projects) and prints
activity, model and effort use, context size, rejected tool calls and the user's
prompts for a time window. The window starts at the previous review's mark in
the state file, or 7 days ago when there is none.

  usage_stats.py            full summary since the last mark
  usage_stats.py --check    only the number of new prompts since the last mark
  usage_stats.py --mark     record now as the end of the reviewed window
  usage_stats.py --hours 24 full summary for the last 24 hours
"""
import argparse
import collections
import datetime as dt
import glob
import json
import os
import re
import sys
import time

CONFIG_DIR = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
STATE_DIR = os.environ.get("USAGE_REVIEW_STATE_DIR") or os.path.expanduser(
    "~/.local/state/usage-review"
)
STATE_FILE = os.path.join(STATE_DIR, "state.json")
REPORTS_DIR = os.path.join(STATE_DIR, "reports")
DEFAULT_HOURS = 168
REPORT_KEEP_DAYS = 30
SELF_PROMPT = re.compile(r"^/?([\w-]+:)?usage-review\b")
MODEL_SET = re.compile(r"Set model to `?([^`\n<]+?)`?(?: and|\n|$|<)")
EFFORT_SET = re.compile(r"Set effort level to ([a-z]+)")
DENIED = re.compile(r"^\s*The user doesn't want to proceed")


def load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(state):
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, indent=2, sort_keys=True)
    os.replace(tmp, STATE_FILE)


def parse_ts(value):
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return None


def project_of(cwd):
    """Collapse a worktree path to the repo it belongs to."""
    if not cwd:
        return "?"
    cwd = re.sub(r"(/\.claude)?/worktrees/[^/]+.*$", "", cwd)
    home = os.path.expanduser("~")
    return "~" + cwd[len(home):] if cwd.startswith(home) else cwd


def text_of(content):
    """The user-typed text of a message, or None for tool results."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        if any(isinstance(c, dict) and c.get("type") == "tool_result" for c in content):
            return None
        parts = [c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"]
        return "\n".join(parts) if parts else None
    return None


def as_prompt(text):
    """Normalise a user message to the prompt the user typed, or None to skip it."""
    text = text.strip()
    if text.startswith("<command-name>"):
        name = re.search(r"<command-name>(.*?)</command-name>", text, re.S)
        args = re.search(r"<command-args>(.*?)</command-args>", text, re.S)
        return ((name.group(1) if name else "/?") + " " + (args.group(1).strip() if args else "")).strip()
    if text.startswith("<"):
        return None
    return text


def tool_result_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(c.get("text", "") for c in content if isinstance(c, dict))
    return ""


def tool_label(name, tool_input):
    if name == "Bash":
        command = re.sub(r"^\s*cd\s+\S+\s*(&&|;)\s*", "", tool_input.get("command") or "")
        return "Bash: " + " ".join(command.split()[:2])
    if name in ("Edit", "Write", "Read"):
        path = tool_input.get("file_path") or ""
        return f"{name}: {os.path.basename(os.path.dirname(path))}/"
    return name


def scan(since, until):
    root = os.path.join(CONFIG_DIR, "projects")
    files = [
        f
        for f in glob.glob(os.path.join(root, "**", "*.jsonl"), recursive=True)
        if os.path.getmtime(f) >= since
    ]
    r = {
        "prompts": [],
        "sessions": set(),
        "subagent_runs": 0,
        "interrupts": 0,
        "models": collections.Counter(),
        "tokens": collections.defaultdict(collections.Counter),
        "subagent_tokens": collections.Counter(),
        "ctx_max": {},
        "model_sets": collections.Counter(),
        "effort_sets": collections.Counter(),
        "commands": collections.Counter(),
        "tools": collections.Counter(),
        "denied": collections.Counter(),
        "projects": collections.Counter(),
        "hours": collections.Counter(),
        "days": collections.Counter(),
    }
    for path in files:
        sub = "/subagents/" in path
        seen_ids = set()
        tool_uses = {}
        counted_sub = False
        try:
            fh = open(path, errors="ignore")
        except OSError:
            continue
        with fh:
            for line in fh:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                t = parse_ts(e.get("timestamp"))
                if t is None or t < since or t > until:
                    continue
                msg = e.get("message") if isinstance(e.get("message"), dict) else {}
                sid = e.get("sessionId")
                if e.get("type") == "assistant":
                    for c in msg.get("content") or []:
                        if isinstance(c, dict) and c.get("type") == "tool_use":
                            tool_uses[c.get("id")] = (c.get("name"), c.get("input") or {})
                            if not sub:
                                r["tools"][c.get("name")] += 1
                    # A response is split into one line per content block, each
                    # repeating the usage; count each response once.
                    mid = msg.get("id") or e.get("requestId")
                    model = msg.get("model")
                    if not model or model == "<synthetic>" or mid in seen_ids:
                        continue
                    seen_ids.add(mid)
                    if sub and not counted_sub:
                        r["subagent_runs"] += 1
                        counted_sub = True
                    u = msg.get("usage") or {}
                    tok = {k: u.get(k) or 0 for k in (
                        "input_tokens", "output_tokens",
                        "cache_read_input_tokens", "cache_creation_input_tokens")}
                    r["models"][model] += 1
                    r["tokens"][model].update(tok)
                    if sub:
                        r["subagent_tokens"].update(tok)
                    elif sid:
                        ctx = tok["input_tokens"] + tok["cache_read_input_tokens"] + tok["cache_creation_input_tokens"]
                        r["ctx_max"][sid] = max(r["ctx_max"].get(sid, 0), ctx)
                elif e.get("type") == "user" and not e.get("isMeta"):
                    content = msg.get("content")
                    if isinstance(content, list):
                        for c in content:
                            if (isinstance(c, dict) and c.get("type") == "tool_result"
                                    and DENIED.match(tool_result_text(c.get("content")))):
                                name, inp = tool_uses.get(c.get("tool_use_id"), ("?", {}))
                                r["denied"][tool_label(name, inp)] += 1
                    text = text_of(content)
                    if text is None or sub:
                        continue
                    if "<local-command-stdout>" in text:
                        for m in MODEL_SET.findall(text):
                            r["model_sets"][m.strip()] += 1
                        for m in EFFORT_SET.findall(text):
                            r["effort_sets"][m] += 1
                        continue
                    if text.startswith("[Request interrupted"):
                        r["interrupts"] += 1
                        continue
                    prompt = as_prompt(text)
                    if not prompt or SELF_PROMPT.match(prompt):
                        continue
                    if prompt.startswith("/"):
                        r["commands"][prompt.split()[0]] += 1
                    when = dt.datetime.fromtimestamp(t)
                    proj = project_of(e.get("cwd"))
                    r["prompts"].append((t, sid, proj, prompt))
                    r["sessions"].add(sid)
                    r["projects"][proj] += 1
                    r["hours"][when.hour] += 1
                    r["days"][when.strftime("%a %m-%d")] += 1
    r["prompts"].sort()
    return r


def fmt_tokens(n):
    for unit, size in (("B", 1e9), ("M", 1e6), ("k", 1e3)):
        if n >= size:
            return f"{n / size:.1f}{unit}"
    return str(n)


def latest_report():
    reports = sorted(glob.glob(os.path.join(REPORTS_DIR, "*.md")))
    return reports[-1] if reports else None


def print_summary(r, since, until, max_prompts):
    out = print
    stamp = lambda t: dt.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M")
    out(f"# Window: {stamp(since)} → {stamp(until)} ({(until - since) / 3600:.1f}h)")
    out(f"State dir: {STATE_DIR}")
    out(f"Previous report: {latest_report() or 'none'}")
    state = load_state()
    if state.get("quota"):
        out(f"Last recorded quota: {state['quota']}")
    out("")
    out("## Activity")
    out(f"prompts {len(r['prompts'])}, sessions {len(r['sessions'])}, "
        f"subagent runs {r['subagent_runs']}, interrupts {r['interrupts']}")
    out("by project: " + ", ".join(f"{p} {n}" for p, n in r["projects"].most_common(10)))
    out("by day: " + ", ".join(f"{d} {n}" for d, n in sorted(r["days"].items())))
    out("by hour: " + ", ".join(f"{h:02d}h {n}" for h, n in sorted(r["hours"].items())))
    out("")
    out("## Models (one row per API response)")
    for model, n in r["models"].most_common():
        t = r["tokens"][model]
        out(f"{model}: {n} responses, out {fmt_tokens(t['output_tokens'])}, "
            f"cache read {fmt_tokens(t['cache_read_input_tokens'])}, "
            f"cache write {fmt_tokens(t['cache_creation_input_tokens'])}, "
            f"uncached in {fmt_tokens(t['input_tokens'])}")
    st = r["subagent_tokens"]
    out(f"of which subagents: out {fmt_tokens(st['output_tokens'])}, "
        f"cache read {fmt_tokens(st['cache_read_input_tokens'])}")
    out("/model switches: " + (", ".join(f"{m} {n}" for m, n in r["model_sets"].most_common()) or "none"))
    out("effort switches: " + (", ".join(f"{m} {n}" for m, n in r["effort_sets"].most_common()) or "none"))
    out("")
    out("## Context (peak per main session)")
    peaks = sorted(r["ctx_max"].values())
    if peaks:
        out(f"sessions {len(peaks)}, median {fmt_tokens(peaks[len(peaks) // 2])}, "
            f">150k {sum(p > 150_000 for p in peaks)}, >400k {sum(p > 400_000 for p in peaks)}, "
            f"max {fmt_tokens(peaks[-1])}")
    out("")
    out("## Slash commands")
    out(", ".join(f"{c} {n}" for c, n in r["commands"].most_common(25)) or "none")
    out("")
    out("## Tools (main sessions)")
    out(", ".join(f"{c} {n}" for c, n in r["tools"].most_common(20)) or "none")
    out("")
    out("## Tool calls the user rejected")
    out(", ".join(f"{c} ×{n}" for c, n in r["denied"].most_common(20)) or "none")
    out("")
    prompts = r["prompts"]
    shown = prompts[-max_prompts:]
    out(f"## Prompts ({len(shown)} most recent of {len(prompts)}; session id prefix, project)")
    for t, sid, proj, text in shown:
        one_line = " ".join(text.split())
        if len(one_line) > 300:
            one_line = one_line[:300] + "…"
        out(f"- {stamp(t)} [{(sid or '?')[:8]} {proj}] {one_line}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hours", type=float, help="window length; overrides the last mark")
    ap.add_argument("--check", action="store_true", help="print only the count of new prompts")
    ap.add_argument("--mark", action="store_true", help="record now as the end of the reviewed window")
    ap.add_argument("--max-prompts", type=int, default=150)
    args = ap.parse_args()

    now = time.time()
    state = load_state()
    if args.mark:
        state["last_mark"] = now
        save_state(state)
        cutoff = now - REPORT_KEEP_DAYS * 86400
        for f in glob.glob(os.path.join(REPORTS_DIR, "*.md")):
            if os.path.getmtime(f) < cutoff:
                os.remove(f)
        print("marked", dt.datetime.fromtimestamp(now).isoformat(timespec="seconds"))
        return
    since = now - args.hours * 3600 if args.hours else state.get("last_mark") or now - DEFAULT_HOURS * 3600
    r = scan(since, now)
    if args.check:
        print(len(r["prompts"]))
        return
    print_summary(r, since, now, args.max_prompts)


if __name__ == "__main__":
    sys.exit(main())
