# claude-config

My personal Claude Code configuration (`~/.claude`), version-controlled.

## Statusline

![Statusline example](images/statusline.png)

## Setting up on a new machine

```bash
# 1. Clone this repo to a location of your choice
git clone git@github.com:akshadpai/claude-config.git ~/claude-config

# 2. Remove any existing config and create a symlink
rm -rf ~/.claude
ln -s ~/claude-config ~/.claude

# 3. Strip private autoMode rules from settings.json on commit (see "Settings" below)
cd ~/claude-config
git config filter.settings-private.clean "jq --indent 2 'del(.autoMode)'"
git config filter.settings-private.smudge 'f="$HOME/.claude/settings.private.json"; if [ -f "$f" ]; then jq --indent 2 -s ".[0] * .[1]" /dev/stdin "$f"; else cat; fi'
git config filter.settings-private.required true
```

## Settings

`settings.json` is committed without its `autoMode` block. The `settings-private` filter in `.gitattributes` removes it on commit, so the work-specific auto mode rules never reach this public repo. Those rules live in the ignored `settings.private.json`, and the filter merges them back into `settings.json` whenever git rewrites it. When you change `autoMode`, change it in `settings.private.json` too, or the next checkout restores the old rules. Claude Code reads `autoMode` only from `~/.claude/settings.json` (and managed settings or `--settings`), so the rules can't move to a separate file Claude Code loads.

## Herdr

The Herdr config lives in `herdr/` and is symlinked into place:

```bash
mkdir -p ~/.config/herdr
ln -sf ~/claude-config/herdr/config.toml ~/.config/herdr/config.toml
```

### Auto-named tabs

`herdr/auto-name.py` names a Herdr tab after what its panes are working on, using Claude Haiku. It only renames tabs still showing Herdr's default number, or a name it set itself. It also gives each Claude pane a display-only title, unless you've named the pane yourself. Both are on by default; turn either off by creating `herdr/auto-name.toml`, which git ignores, containing `tabs = false` or `panes = false`. Its records and error log are in `~/.local/state/herdr-auto-name/`. It runs as a `Stop` hook in `settings.json`.

On `/clear` it resets the names: a `SessionStart` hook clears the pane's name and title and, if the pane is alone in its tab, puts the tab back to its number, even when you named them yourself. The new conversation is then named afresh.

## Usage review

`/usage-review` reviews recent Claude Code use from the local transcripts and suggests improvements, including proposed edits to `CLAUDE.md` files, memory and settings. It re-runs every 30 minutes by default; pass an interval such as `2h`, `--once` for a single run, or `--stop` to cancel. Its state, reports and proposal log live outside the repo in `~/.local/state/usage-review/`.
