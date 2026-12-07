---
description: Pull the latest changes to your Claude Code config (~/.claude / claude-config repo)
---

Sync `~/claude-config` (symlinked to `~/.claude`) with its remote:

1. Run `git -C ~/claude-config status` to check for uncommitted local changes.
2. If there are any, stash them with `git -C ~/claude-config stash push -m "config-pull autostash"`. Tracked changes are enough: leave untracked files where they are.
3. Run `git -C ~/claude-config pull` to fetch and merge the latest changes.
4. If the pull fails because the current branch no longer exists on the remote ("no such ref was fetched"), see "Merged branch" below.
5. If you stashed, re-apply with `git -C ~/claude-config stash pop`, whether or not the pull succeeded.
6. Report the result concisely: what changed (e.g. `git -C ~/claude-config log --oneline HEAD@{1}..HEAD` if the pull moved HEAD), or "already up to date" if nothing changed. Say which local changes were stashed and re-applied, and whether the branch was switched.

If the pull fails for any other reason (merge conflict, diverged history, etc.), stop and show the user the error rather than trying to auto-resolve it.

If `stash pop` conflicts, stop and show the user the conflicting files. The stash is kept when a pop conflicts, so don't drop it, and don't discard or reset anything to get past the conflict.

## Merged branch

A branch whose PR was merged is deleted on the remote, so the pull has nothing to fetch. Switch to `main` only when both of these hold:

- The branch's PR is merged: `gh pr list --repo akshadpai/claude-config --head <branch> --state merged --json number,headRefOid` returns a PR.
- Nothing local is missing from that PR: `git -C ~/claude-config rev-parse HEAD` equals the PR's `headRefOid`. PRs are squash-merged, so don't test this with `git branch --merged`.

Then run `git -C ~/claude-config checkout main` and `git -C ~/claude-config pull --ff-only`, and carry on from step 5. Leave the old local branch in place and mention it in the report.

If either check fails (no merged PR, a closed PR, or local commits the PR doesn't have), stay on the branch, re-apply the stash, and show the user the error.
