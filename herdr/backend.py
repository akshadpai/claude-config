#!/usr/bin/env python3
"""One interface to Herdr for the herdr scripts, in Herdr TUI or the Herdr app.

Herdr TUI is the `herdr` CLI: a pane has HERDR_ENV=1 and HERDR_PANE_ID. The
Herdr app is `herdr-app`, on herdr-core (`hc`): a pane has HC_TERMINAL_ID.
`detect()` returns the backend for the environment, preferring the TUI when
both are set, or None outside Herdr. A backend fetches the layout once and
reuses it for the rest of the run.

As a command, for use from Markdown commands:

    backend.py env                 print tui, app or none
    backend.py notify TITLE BODY   show a notification
    backend.py close-self          close the pane this runs in

`env` prints none for an `hc` terminal outside the app's tabs. `notify` and
`close-self` exit 1 with a message outside Herdr.
"""

import functools
import glob
import json
import os
import subprocess
import sys

SESSIONS_DIR = os.path.expanduser("~/.claude/sessions")


class BackendError(RuntimeError):
    pass


class NotInApp(BackendError):
    """HC_TERMINAL_ID is set, but the terminal isn't in a Herdr app tab (such as one from `hc run`)."""


def run_json(cmd, timeout=None, stdin=None):
    """Run a command and return its JSON output (None when it prints nothing)."""
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, input=stdin)
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        raise BackendError(f"{' '.join(cmd)} failed: {detail}")
    return json.loads(result.stdout) if result.stdout.strip() else None


def claude_transcript(session):
    """The transcript file of a Claude session, or None."""
    if not session:
        return None
    matches = glob.glob(os.path.expanduser(f"~/.claude/projects/*/{session}.jsonl"))
    return matches[0] if matches else None


class Pane:
    """A pane, the same shape in both backends.

    agent: "claude" when Claude Code runs in it. session: its Claude session id.
    title: the program's terminal title. label: the name the pane was given.
    auto_title: the TUI's display-only title (None in the app, which has only
    the name). cwd and live_cwd: where it is, and its foreground program's folder.
    """

    id = tab_id = terminal = None
    agent = session = label = auto_title = cwd = live_cwd = None
    title = ""


class Tab:
    """id, label as shown, and pane_count."""

    def __init__(self, id, label, pane_count, raw):
        self.id, self.label, self.pane_count, self.raw = id, label, pane_count, raw


# --- Herdr TUI -------------------------------------------------------------


class TuiPane(Pane):
    def __init__(self, raw):
        self.raw = raw
        self.id = raw["pane_id"]
        self.tab_id = raw.get("tab_id")
        self.agent = raw.get("agent")
        self.session = (raw.get("agent_session") or {}).get("value")
        self.title = raw.get("terminal_title_stripped") or ""
        self.label = raw.get("label")
        self.auto_title = raw.get("title")
        self.cwd = raw.get("cwd")
        self.live_cwd = raw.get("foreground_cwd")


class TuiBackend:
    kind = "tui"
    names_known = True

    def __init__(self, timeout=None):
        self.timeout = timeout
        self.own_id = os.environ["HERDR_PANE_ID"]
        self._own = None

    def herdr(self, *args):
        result = run_json(["herdr", *args], self.timeout)
        return result["result"] if result is not None else None

    def own_pane(self):
        if self._own is None:
            self._own = self.pane(self.own_id)
        return self._own

    def pane(self, pane_id):
        return TuiPane(self.herdr("pane", "get", pane_id)["pane"])

    def fresh(self):
        """The backend for checks after a long wait. TUI lookups are never cached."""
        return self

    def tab(self):
        raw = self.herdr("tab", "get", self.own_pane().tab_id)["tab"]
        return Tab(raw["tab_id"], raw["label"], raw.get("pane_count"), raw)

    def tab_panes(self):
        """Every pane in this pane's tab, this one included."""
        own = self.own_pane()
        panes = self.herdr("pane", "list", "--workspace", own.raw["workspace_id"])["panes"]
        return [TuiPane(raw) for raw in panes if raw["tab_id"] == own.tab_id]

    def neighbor(self, direction):
        """The pane up, down, left or right of this one, or None."""
        found = self.herdr("pane", "neighbor", "--pane", self.own_id, "--direction", direction)["neighbor"]
        neighbor_id = found.get("neighbor_pane_id")
        return self.pane(neighbor_id) if neighbor_id else None

    def own_width(self):
        """This pane's width in columns."""
        layout = self.herdr("pane", "layout", "--pane", self.own_id)["layout"]
        return next(pane["rect"]["width"] for pane in layout["panes"] if pane["pane_id"] == self.own_id)

    def split_claude(self, direction, claude_args, prompt):
        """Split this pane without moving focus, start Claude in it in this
        pane's folder, and submit prompt. Returns (agent name, pane id, cwd)."""
        taken = {agent.get("name") for agent in self.herdr("agent", "list")["agents"]}
        name = next(f"impl{n}" for n in range(1, 1000) if f"impl{n}" not in taken)
        cwd = self.own_pane().live_cwd or os.getcwd()
        split = self.herdr("pane", "split", "--pane", self.own_id, "--direction", direction, "--cwd", cwd, "--no-focus")
        new_pane_id = split["pane"]["pane_id"]
        self.herdr(
            "agent", "start", name, "--kind", "claude", "--pane", new_pane_id, "--timeout", "60000",
            *(["--", *claude_args] if claude_args else []),
        )
        self.herdr("agent", "prompt", name, prompt)
        return name, new_pane_id, cwd

    def read_text(self, pane, lines=1000):
        result = subprocess.run(
            ["herdr", "pane", "read", pane.id, "--source", "recent-unwrapped", "--lines", str(lines)],
            capture_output=True,
            text=True,
            timeout=self.timeout,
        )
        return result.stdout

    def close(self, pane):
        self.herdr("pane", "close", pane.id)

    def close_self(self):
        self.herdr("pane", "close", self.own_id)

    def notify(self, title, body):
        self.herdr("notification", "show", title, "--body", body)

    def rename_tab(self, tab, name):
        self.herdr("tab", "rename", tab.id, name)

    def reset_tab_name(self, tab):
        """Put the tab back to its default number."""
        if tab.label != str(tab.raw["number"]):
            self.herdr("tab", "rename", tab.id, str(tab.raw["number"]))

    def set_pane_title(self, pane, title, source):
        self.herdr("pane", "report-metadata", pane.id, "--source", source, "--agent", "claude", "--title", title)

    def clear_pane_title(self, pane, source):
        self.herdr("pane", "report-metadata", pane.id, "--source", source, "--clear-title")

    def reset_pane_name(self, pane, source):
        """Clear the pane's title and any name given to it."""
        self.clear_pane_title(pane, source)
        if pane.label:
            self.herdr("pane", "rename", pane.id, "--clear")


# --- Herdr app -------------------------------------------------------------


class AppPane(Pane):
    """A terminal pane in the app. Program details come from `hc get` on first use."""

    def __init__(self, backend, block, tab_id):
        self.backend = backend
        self.id = block["id"]
        self.terminal = block["content"]["terminal"]
        self.tab_id = tab_id
        self.label = block.get("title") or None
        self.rect = block.get("rect")
        self._info = None

    def info(self):
        if self._info is None:
            self._info = self.backend.terminal_info(self.terminal)
        return self._info

    @property
    def agent(self):
        app = (self.backend.ls_terminal(self.terminal) or {}).get("app")
        if app == "claude-code" or (not app and self.session):
            return "claude"
        return app

    @functools.cached_property
    def session(self):
        return self.backend.claude_session(self.info())

    @property
    def title(self):
        return self.info().get("title") or ""

    @property
    def cwd(self):
        return self.live_cwd or self.info().get("cwd")

    @property
    def live_cwd(self):
        return (self.info().get("foreground") or {}).get("cwd")


def layout_rects(node, rect=(0.0, 0.0, 1.0, 1.0), out=None):
    """Give every block in a tab's layout tree its (x, y, w, h) in the unit square."""
    out = [] if out is None else out
    kind = node.get("type")
    children = node.get("children") or []
    if kind == "block":
        out.append({**node, "rect": rect})
    elif kind in ("row", "column") and children:
        weights = [((child.get("size") or {}).get("weight")) for child in children]
        default = 1 / len(children)
        weights = [w if isinstance(w, (int, float)) and w > 0 else default for w in weights]
        total = sum(weights)
        x, y, w, h = rect
        offset = 0.0
        for child, weight in zip(children, weights):
            share = weight / total
            if kind == "row":
                layout_rects(child, (x + offset * w, y, share * w, h), out)
            else:
                layout_rects(child, (x, y + offset * h, w, share * h), out)
            offset += share
    else:
        for child in children:  # anything else, such as a stack: children share the space
            layout_rects(child, rect, out)
    return out


def neighbor_in(rects, own, direction):
    """The block that shares the most edge with own in direction, or None."""
    eps = 1e-6
    ox, oy, ow, oh = own

    def overlap(a0, a1, b0, b1):
        return min(a1, b1) - max(a0, b0)

    best, best_overlap = None, eps
    for block, (x, y, w, h) in rects:
        touches = {
            "left": abs((x + w) - ox) < eps,
            "right": abs(x - (ox + ow)) < eps,
            "up": abs((y + h) - oy) < eps,
            "down": abs(y - (oy + oh)) < eps,
        }[direction]
        if not touches:
            continue
        shared = overlap(oy, oy + oh, y, y + h) if direction in ("left", "right") else overlap(ox, ox + ow, x, x + w)
        if shared > best_overlap:
            best, best_overlap = block, shared
    return best


class AppBackend:
    kind = "app"

    def __init__(self, timeout=None):
        self.timeout = timeout
        self.own_terminal = os.environ["HC_TERMINAL_ID"]
        self._ls = None
        self._doc = None
        self._own = None

    # Raw calls

    def app_do(self, command, **args):
        cmd = ["herdr-app", "do", command]
        for key, value in args.items():
            cmd += [f"--{key}", value if isinstance(value, str) else json.dumps(value)]
        result = run_json(cmd, self.timeout)
        if isinstance(result, dict) and result.get("error"):
            raise BackendError(f"herdr-app do {command} failed: {result['error']}")
        return result

    def ls(self):
        if self._ls is None:
            self._ls = run_json(["herdr-app", "ls"], self.timeout)
        return self._ls

    def layout_doc(self):
        """The app's layout document in herdr-core: tabs, their split trees and pane names.

        Its format is the app's own and not documented, so callers treat it as optional.
        """
        if self._doc is None:
            request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "doc.get", "params": {"name": "herdr-app"}})
            try:
                reply = run_json(["hc", "connect"], self.timeout, stdin=request + "\n")
                self._doc = reply["result"]["value"]
            except (BackendError, KeyError, TypeError, ValueError):
                self._doc = {}
        return self._doc

    def terminal_info(self, terminal):
        return run_json(["hc", "get", terminal], self.timeout) or {}

    @property
    def names_known(self):
        """Whether pane names could be read (they come from the layout document)."""
        return bool(self.layout_doc())

    def ls_terminal(self, terminal):
        for _, terminal_entry in self._ls_terminals():
            if terminal_entry["terminal"] == terminal:
                return terminal_entry
        return None

    def _ls_terminals(self):
        for space in self.ls().get("spaces", []):
            for tab in space.get("tabs", []):
                for terminal in tab.get("terminals", []):
                    yield tab, terminal

    def claude_session(self, info):
        """The session id of the Claude Code running in a terminal, from ~/.claude/sessions/<pid>.json."""
        pid = (info.get("foreground") or {}).get("pid")
        session = pid and self._session_of_pid(pid)
        if session or not info.get("pid"):
            return session
        # Claude may not be the foreground process: look for a session pid under the terminal's shell.
        parents = {}
        ps = subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, text=True)
        for line in ps.stdout.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                parents[int(parts[0])] = int(parts[1])
        for path in glob.glob(os.path.join(SESSIONS_DIR, "*.json")):
            stem = os.path.basename(path)[: -len(".json")]
            walk = int(stem) if stem.isdigit() else 0
            for _ in range(64):
                walk = parents.get(walk, 0)
                if walk <= 1:
                    break
                if walk == info["pid"]:
                    session = self._session_of_pid(int(stem))
                    if session:
                        return session
                    break
        return None

    @staticmethod
    def _session_of_pid(pid):
        try:
            with open(os.path.join(SESSIONS_DIR, f"{pid}.json"), encoding="utf-8") as f:
                return json.load(f).get("sessionId")
        except (OSError, ValueError):
            return None

    # Layout

    def _own_tab_entry(self):
        for tab, terminal in self._ls_terminals():
            if terminal["terminal"] == self.own_terminal:
                return tab, terminal
        raise NotInApp(f"terminal {self.own_terminal} isn't in any Herdr app tab")

    def in_app(self):
        """Whether this terminal is in a Herdr app tab, not only an `hc` terminal."""
        try:
            self._own_tab_entry()
        except NotInApp:
            return False
        return True

    def _doc_tab(self, tab_id):
        for space in self.layout_doc().get("spaces", []):
            for tab in space.get("tabs", []):
                if tab.get("id") == tab_id:
                    return tab
        return None

    def _tab_blocks(self, tab_id):
        """Terminal blocks of a tab with their rects, from the layout document,
        or from `herdr-app ls` (no rects) when the document can't be read."""
        doc_tab = self._doc_tab(tab_id)
        if doc_tab and doc_tab.get("root"):
            blocks = layout_rects(doc_tab["root"])
            return [b for b in blocks if isinstance(b.get("content"), dict) and b["content"].get("terminal")]
        for space in self.ls().get("spaces", []):
            for tab in space.get("tabs", []):
                if tab.get("id") == tab_id:
                    return [{"id": t["pane"], "content": {"terminal": t["terminal"]}} for t in tab.get("terminals", [])]
        return []

    def own_pane(self):
        if self._own is None:
            tab, terminal = self._own_tab_entry()
            block = next((b for b in self._tab_blocks(tab["id"]) if b["id"] == terminal["pane"]), None)
            block = block or {"id": terminal["pane"], "content": {"terminal": self.own_terminal}}
            self._own = AppPane(self, block, tab["id"])
        return self._own

    def pane(self, pane_id):
        """A fresh look at a pane of this tab."""
        own = self.own_pane()
        for block in self._tab_blocks(own.tab_id):
            if block["id"] == pane_id:
                return AppPane(self, block, own.tab_id)
        raise BackendError(f"no pane {pane_id} in this tab")

    def tab(self):
        tab, _ = self._own_tab_entry()
        return Tab(tab["id"], tab["name"], len(self._tab_blocks(tab["id"])), tab)

    def fresh(self):
        """A backend that fetches the layout again, for checks after a long wait."""
        return AppBackend(self.timeout)

    def tab_panes(self):
        own = self.own_pane()
        return [
            own if block["id"] == own.id else AppPane(self, block, own.tab_id)
            for block in self._tab_blocks(own.tab_id)
        ]

    def neighbor(self, direction):
        own = self.own_pane()
        blocks = self._tab_blocks(own.tab_id)
        own_block = next((b for b in blocks if b["id"] == own.id), None)
        if not own_block or "rect" not in own_block:
            raise BackendError("can't read this tab's layout from the Herdr app to find a pane by direction; use `tab`")
        others = [(b, b["rect"]) for b in blocks if b["id"] != own.id]
        block = neighbor_in(others, own_block["rect"], direction)
        return AppPane(self, block, own.tab_id) if block else None

    def own_width(self):
        return self.own_pane().info().get("cols") or 0

    # Actions

    def split_claude(self, direction, claude_args, prompt):
        """Split this pane with Claude running in this pane's folder and prompt as
        its first message, then put focus back. Returns (agent name, pane id, cwd).
        The agent's name is its terminal address, which `hc read/send/wait` take."""
        own = self.own_pane()
        cwd = own.live_cwd or os.getcwd()
        focused = run_json(["herdr-app", "status"], self.timeout).get("focused_pane")
        shell = os.environ.get("SHELL") or "/bin/zsh"
        # pane.split takes no folder, so a login shell (for the usual PATH) changes to it first.
        argv = [shell, "-lc", 'cd -- "$1" && shift && exec "$@"', "split-agent", cwd, "claude", *claude_args, "--", prompt]
        made = self.app_do("pane.split", pane=own.id, direction=direction, argv=argv)
        if focused:
            self.app_do("pane.focus", pane=focused)
        return made["terminal"], made["pane"], cwd

    def read_text(self, pane, lines=1000):
        result = subprocess.run(
            ["hc", "read", pane.terminal, "--lines", str(lines)], capture_output=True, text=True, timeout=self.timeout
        )
        return result.stdout

    def close(self, pane):
        self.app_do("pane.close", pane=pane.id)

    def close_self(self):
        self.app_do("pane.close", pane=self.own_pane().id)

    def notify(self, title, body):
        # The app offers notify() only to mods, so use macOS's own. Passing the
        # strings as arguments avoids AppleScript quoting.
        script = ["on run argv", "display notification (item 2 of argv) with title (item 1 of argv)", "end run"]
        cmd = ["osascript"]
        for line in script:
            cmd += ["-e", line]
        result = subprocess.run([*cmd, title, body], capture_output=True, text=True, timeout=self.timeout)
        if result.returncode != 0:
            raise BackendError(f"osascript failed: {result.stderr.strip()}")

    def rename_tab(self, tab, name):
        self.app_do("tab.rename", id=tab.id, name=name)

    def reset_tab_name(self, tab):
        """Put the tab back to its default number: an empty name in the app."""
        doc_tab = self._doc_tab(tab.id)
        named = bool(doc_tab.get("name")) if doc_tab else not tab.label.isdigit()
        if named:
            self.app_do("tab.rename", id=tab.id, name="")

    def set_pane_title(self, pane, title, source):
        # The app has no display-only title: the pane's name is the only one.
        self.app_do("pane.rename", pane=pane.id, name=title)

    def clear_pane_title(self, pane, source):
        # Without the layout document the name is unknown, so clear it anyway.
        if pane.label or not self.names_known:
            self.app_do("pane.rename", pane=pane.id, name="")

    def reset_pane_name(self, pane, source):
        self.clear_pane_title(pane, source)


def detect(timeout=None):
    """The backend for the Herdr this runs in, or None outside Herdr."""
    if os.environ.get("HERDR_ENV") == "1" and os.environ.get("HERDR_PANE_ID"):
        return TuiBackend(timeout)
    if os.environ.get("HC_TERMINAL_ID"):
        return AppBackend(timeout)
    return None


def main(argv):
    usage = f"usage: {os.path.basename(sys.argv[0])} env | notify TITLE BODY | close-self"
    if not argv:
        sys.exit(usage)
    backend = detect()
    command = argv[0]
    if command == "env" and len(argv) == 1:
        if backend and backend.kind == "app" and not backend.in_app():
            backend = None
        print(backend.kind if backend else "none")
        return
    if {"notify": 3, "close-self": 1}.get(command) != len(argv):
        sys.exit(usage)
    if backend is None:
        sys.exit("Not running inside Herdr.")
    try:
        if command == "notify":
            backend.notify(argv[1], argv[2])
        else:
            backend.close_self()
    except BackendError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main(sys.argv[1:])
