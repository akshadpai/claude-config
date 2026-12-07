#!/usr/bin/env python3
"""Split the current Herdr pane (TUI or app), start Claude in the new pane, and send it a prompt.

Usage: split-agent.py [--model MODEL] [--effort EFFORT] <auto|right|down|vertical|horizontal> <prompt-file>

`vertical` puts the new pane beside this one (right) and `horizontal` puts it
below (down), matching Herdr's split_vertical / split_horizontal bindings.
`auto` splits right when the pane is wide enough for two readable columns,
otherwise down. `--model` and `--effort` are passed to `claude`; without them it
starts on the saved defaults.

In the Herdr app the agent's name is its terminal address (for `hc read`).
"""

import argparse
import sys

from backend import BackendError, detect

DIRECTIONS = {"right": "right", "vertical": "right", "down": "down", "horizontal": "down"}
MIN_COLUMN_WIDTH = 100

parser = argparse.ArgumentParser()
parser.add_argument("direction", choices=["auto", *DIRECTIONS])
parser.add_argument("prompt_file")
parser.add_argument("--model")
parser.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
args = parser.parse_args()

backend = detect()
if backend is None:
    sys.exit("Not running inside a Herdr pane.")

prompt = open(args.prompt_file, encoding="utf-8").read().strip()
if not prompt:
    sys.exit(f"{args.prompt_file} is empty.")

claude_args = [*(["--model", args.model] if args.model else []), *(["--effort", args.effort] if args.effort else [])]
try:
    if args.direction == "auto":
        direction = "right" if backend.own_width() >= 2 * MIN_COLUMN_WIDTH else "down"
    else:
        direction = DIRECTIONS[args.direction]
    name, new_pane_id, cwd = backend.split_claude(direction, claude_args, prompt)
except BackendError as error:
    sys.exit(str(error))

settings = " ".join(claude_args) or "default model and effort"
print(f"Started Claude agent '{name}' in pane {new_pane_id} (split {direction}, cwd {cwd}, {settings}).")
