---
description: Finish a task - remove its worktree and merged branch, stop what the session started, clean up its test data, then close the Herdr pane
argument-hint: [--keep-pane]
---

Wrap up the work this session did, so nothing it started is left behind, then close the Herdr pane it runs in.

Only clean up what this session created or started. Find it in the conversation: worktrees it added, servers and background shells it launched, seed or scratch scripts it wrote, settings it changed. If something might belong to the user or another session, leave it alone and mention it in the report.

1. **Take stock.** List what this session left behind:
   - **Worktree:** the worktree it created (`git worktree add …`), if it still exists in `git worktree list`.
   - **Branch:** the worktree's branch, and whether its PR is merged (`gh pr view <branch> --json state,mergedAt`).
   - **Processes:** servers, watchers and background shells it started that are still running. Check each by its port (`lsof -tiTCP:<port> -sTCP:LISTEN`) or by a distinctive part of its command line (`pgrep -f`).
   - **Test data:** seed or scratch scripts it wrote that have a cleanup mode, and any settings, flags or config rows it changed along with their previous values.
   - **Uncommitted work:** run `git -C <worktree> status --short` and `git -C <worktree> log @{u}..` (or against the base branch if it was never pushed). Ignore untracked files the setup copied in, such as build output, dependencies or a local `.env`. Anything else counts as work that would be lost.

2. **Confirm once.** Show one checklist of everything you're about to do, ending with closing the pane, and wait for the user to say yes. If step 1 found uncommitted or unpushed work, show it at the top and don't touch that worktree unless the user says to discard it.

3. **Clean up, in this order,** checking each step's result before the next:
   1. Run each seed script's cleanup mode while its worktree still exists. Confirm with a count query, or the script's own check, that nothing it created is left. Then put back each setting you changed to the value you noted.
   2. Stop the processes from step 1. Check that each port is free and each process is gone.
   3. Delete the seed and scratch scripts.
   4. Remove the worktree with `git worktree remove <path>` from the repo root. Add `--force` only when the only files left are the untracked setup copies from step 1.
   5. Delete the branch with `git branch -D <branch>`, but only if its PR is merged. Otherwise keep it and say so.

4. **Report.** Write a short summary: what was removed, stopped or reset, and anything you left alone and why. If Claude is running in Herdr (`$HERDR_PANE_ID` is set), also send it with `herdr notification show "Done" --body "<summary>"`, because the summary disappears when the pane closes.

5. **Close the pane** with `herdr pane close "$HERDR_PANE_ID"`, as the very last action. Skip it if:
   - `$ARGUMENTS` contains `--keep-pane`,
   - `$HERDR_PANE_ID` isn't set, or
   - any step above failed or was skipped because of unsaved work. Leave the pane open so the user can see why.
