---
description: Finish a task - remove its worktree and merged branch, stop what the session started, clean up its test data, then close the Herdr pane
argument-hint: [--keep-pane]
---

Wrap up the work this session did, so nothing it started is left behind, then close the Herdr pane it runs in.

Typing `/done` is the go-ahead. Don't ask for confirmation, offer options, or wait for a reply: work out the scope, clean it up, report, and close the pane.

**Scope** is this session and the task it worked on: the worktree and branch it worked in (even if the worktree existed before the session started), the ticket's seed data and scratch scripts, the servers, watchers and background shells it launched, and the settings it changed. Leave everything else alone, such as other worktrees, other tickets' seed data, servers the session didn't start, and remote branches that a PR still links to. Don't ask about them. List them in the report instead.

1. **Take stock.** List what's in scope:
   - **Worktree:** the worktree the session worked in, if it still exists in `git worktree list`.
   - **Branch:** the worktree's branch, and whether its PR is merged (`gh pr view <branch> --json state,mergedAt`).
   - **Processes:** servers, watchers and background shells the session started that are still running. Check each by its port (`lsof -tiTCP:<port> -sTCP:LISTEN`) or by its worktree path in the command line (`pgrep -fl <worktree path>`). A dev server can leave child processes behind, such as esbuild watchers or an AppSignal agent, after its port closes.
   - **Test data:** seed or scratch scripts the session wrote that have a cleanup mode, and any settings, flags or config rows it changed along with their previous values.
   - **Uncommitted work:** run `git -C <worktree> status --short` and `git -C <worktree> log @{u}..` (or against the base branch if it was never pushed). Ignore untracked files the setup copied in, such as build output, dependencies or a local `.env`. Anything else counts as work that would be lost.

2. **Clean up, in this order,** checking each step's result before the next:
   1. Run each seed script's cleanup mode while its worktree still exists. Confirm with a count query, or the script's own check, that nothing it created is left. Then put back each setting you changed to the value you noted.
   2. Stop the processes from step 1. Check that each port is free and each process is gone.
   3. Delete the seed and scratch scripts.
   4. Remove the worktree with `git worktree remove <path>` from the repo root. Add `--force` only when the only files left are the untracked setup copies from step 1. If step 1 found uncommitted or unpushed work, skip this step and the next, and keep the worktree.
   5. Delete the branch with `git branch -D <branch>`, but only if its PR is merged. Otherwise keep it.

3. **Report.** Write a short summary: what was removed, stopped or reset, and what you left alone and why. If Claude is running in Herdr TUI or the Herdr app (`~/.claude/herdr/backend.py env` prints `tui` or `app`, not `none`), also send it with `~/.claude/herdr/backend.py notify "Done" "<summary>"`, because the summary disappears when the pane closes.

4. **Close the pane** with `~/.claude/herdr/backend.py close-self`, as the very last action. Skip it if:
   - `$ARGUMENTS` contains `--keep-pane`,
   - `~/.claude/herdr/backend.py env` printed `none` (not running in either Herdr), or
   - any step above failed, or kept a worktree because of uncommitted or unpushed work. Leave the pane open so the user can see why.
