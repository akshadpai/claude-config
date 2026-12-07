#!/usr/bin/env python3
"""Print the conversation of the agent in a neighbouring Herdr pane, or every
other pane in the current tab, in Herdr TUI or the Herdr app.

Usage: pane-context.py [--close] <tab|up|down|left|right|top|bottom>

Claude panes are read from their session transcript; any other pane falls
back to Herdr's terminal scrollback.
"""

import json
import os
import sys

from backend import BackendError, claude_transcript, detect

DIRECTIONS = {"up": "up", "top": "up", "down": "down", "bottom": "down", "left": "left", "right": "right"}
MAX_CHARS = 80_000
TOOL_RESULT_CHARS = 500


def truncate(text, limit):
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[:limit] + f" … [{len(text) - limit} more chars]"


def render_transcript(path):
    lines = []
    for raw in open(path, encoding="utf-8"):
        entry = json.loads(raw)
        if entry.get("type") not in ("user", "assistant") or entry.get("isMeta") or entry.get("isSidechain"):
            continue
        content = (entry.get("message") or {}).get("content")
        if isinstance(content, str):
            content = [{"type": "text", "text": content}]
        speaker = "USER" if entry["type"] == "user" else "ASSISTANT"
        for block in content or []:
            match block.get("type"):
                case "text" if block["text"].strip():
                    lines.append(f"{speaker}: {block['text'].strip()}")
                case "tool_use":
                    lines.append(f"TOOL CALL {block['name']}: {truncate(json.dumps(block.get('input')), 300)}")
                case "tool_result":
                    result = block.get("content")
                    if isinstance(result, list):
                        result = "\n".join(b.get("text", "") for b in result if b.get("type") == "text")
                    lines.append(f"TOOL RESULT: {truncate(str(result or ''), TOOL_RESULT_CHARS)}")
    return "\n\n".join(lines)


def print_pane(backend, pane, max_chars):
    transcript = claude_transcript(pane.session) if pane.agent == "claude" else None

    print(f"=== Pane {pane.id} ({pane.agent or 'shell'}): {pane.title}")
    print(f"cwd: {pane.cwd}")

    if transcript:
        print(f"Source: Claude transcript {transcript}\n")
        text = render_transcript(transcript)
    else:
        print("Source: terminal scrollback (no Claude transcript found)\n")
        text = backend.read_text(pane, 1000)

    if len(text) > max_chars:
        print(f"[Earlier conversation omitted; showing the last {max_chars} chars]\n")
        text = text[-max_chars:]
    print(text + "\n")


def main(target, close):
    backend = detect()
    if backend is None:
        sys.exit("Not running inside a Herdr pane.")

    own_pane = backend.own_pane()
    if target == "tab":
        panes = [pane for pane in backend.tab_panes() if pane.id != own_pane.id]
        if not panes:
            sys.exit("No other panes in this tab.")
    else:
        direction = DIRECTIONS[target]
        neighbor = backend.neighbor(direction)
        if not neighbor:
            sys.exit(f"No pane {direction} of this one.")
        panes = [neighbor]

    for pane in panes:
        print_pane(backend, pane, MAX_CHARS // len(panes))

    if close:
        for pane in panes:
            backend.close(pane)
            print(f"Closed pane {pane.id}")


args = sys.argv[1:]
close = "--close" in args
if close:
    args.remove("--close")
target = args[0].lower() if len(args) == 1 else ""
if target != "tab" and target not in DIRECTIONS:
    sys.exit(f"usage: {os.path.basename(sys.argv[0])} [--close] <tab|{'|'.join(DIRECTIONS)}>")

try:
    main(target, close)
except BackendError as error:
    sys.exit(str(error))
