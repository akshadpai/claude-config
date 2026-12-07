---
description: Pull the latest changes to your Claude Code config (~/.claude / claude-config repo)
---

Sync `~/claude-config` (symlinked to `~/.claude`) with its remote:

1. Run `git -C ~/claude-config status` to check for uncommitted local changes.
2. If there are any, stash them with `git -C ~/claude-config stash push -m "config-pull autostash"`. Tracked changes are enough: leave untracked files where they are.
3. Run `git -C ~/claude-config pull` to fetch and merge the latest changes.
4. If you stashed, re-apply with `git -C ~/claude-config stash pop`, whether or not the pull succeeded.
5. Report the result concisely: what changed (e.g. `git -C ~/claude-config log --oneline HEAD@{1}..HEAD` if the pull moved HEAD), or "already up to date" if nothing changed. Say which local changes were stashed and re-applied.

If the pull fails (merge conflict, diverged history, etc.), stop and show the user the error rather than trying to auto-resolve it.

If `stash pop` conflicts, stop and show the user the conflicting files. The stash is kept when a pop conflicts, so don't drop it, and don't discard or reset anything to get past the conflict.
