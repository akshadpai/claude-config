---
description: Orient on the Herdr config before changing settings or key bindings
---

The user wants to work on their Herdr config this session. First work out which Herdr they mean: Herdr TUI (the `herdr` CLI) or the Herdr Mac app (`herdr-app`). Go by what the user says. If they don't say, run `~/.claude/herdr/backend.py env`, which prints `tui`, `app` or `none`, and use the one this session runs in. If it prints `none`, ask. Keep the matching notes in mind for the rest of the session.

**Herdr TUI**

- **Edit `~/claude-config/herdr/config.toml`.** `~/.config/herdr/config.toml` is a symlink to it. Everything else in `~/.config/herdr/` (sockets, logs, `session.json`, session snapshots) is Herdr's own state, so leave it alone.
- **Look up options in the installed version, not the website.** `herdr --version` and `herdr --default-config` show every option the installed build supports and which `[section]` it belongs in. The online docs can be ahead of the installed release.
- **Validate, then apply.** Run `herdr config check` after every edit and fix anything it reports, then `herdr server reload-config` so the change takes effect without restarting Herdr.
- **Scripts that key bindings run** (`[[keys.command]]`) go in `~/claude-config/herdr/`, next to `pane-context.py`.

**Herdr app**

- **Its config is `~/.config/herdr-app/`**: `settings.json`, `keys.json`, `layouts/`, `mods/` and `themes/`. It isn't in this repo, and the app doesn't read the TUI's `config.toml`.
- **Read the app's own guide before changing anything.** `herdr-app --skill` prints it, and `~/.config/herdr-app/AGENTS.md` is the full version. Between them they cover which file holds what, which changes apply live, and every command. Follow them rather than guessing. `herdr-app commands` lists each command with its arguments, and `herdr-app status` reports errors from files and mods after an edit.

**Both**

- **`~/claude-config` is a git repo** (`origin` is `https://github.com/akshadpai/claude-config`). Use the normal branch, commit and PR workflow, and confirm with the user before pushing. For anything else in that repo, see `/claude-config`.

Don't take any action yet beyond noting this. Wait for the user's actual request.
