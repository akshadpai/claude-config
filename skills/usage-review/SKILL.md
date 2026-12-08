---
name: usage-review
description: Review recent Claude Code usage from local session transcripts and suggest numbered improvements to prompts, model and effort choice, and how much of the subscription gets used, plus proposed edits to CLAUDE.md files, memory, settings, agents, skills and hooks. Re-runs every 30 minutes by default and stops after 8 hours. Use for "review my Claude Code usage", "how can I use Claude better", or "/usage-review".
argument-hint: "[interval like 30m or 2h] [--for 4h] | --once | --stop"
---

Review how the user has been using Claude Code since the last review, and suggest changes: to how they prompt, which model and effort they pick, how much of their plan they use, and to the config files that shape every session.

The data comes from `scripts/usage_stats.py` in this skill's folder. It reads the local transcripts under `~/.claude/projects/` and keeps its state in `~/.local/state/usage-review/` (`state.json`, `reports/`, `proposals.md`). If `$CLAUDE_CONFIG_DIR` is set, read it in place of `~/.claude` throughout. Run it with `python3 <this skill's folder>/scripts/usage_stats.py`.

## 1. Schedule

Read `$ARGUMENTS`:

- **`--stop`**: find this skill's job with `CronList` (its prompt starts with `/usage-review --tick`), delete it with `CronDelete`, remove `loop_until` from `state.json`, say so, and stop.
- **`--tick`**: a scheduled run. Go to step 2.
- **`--once`**: a single review with no schedule. Go to step 3.
- **Empty, or an interval** such as `30m`, `1h` or `2h`: the interval defaults to `30m`. `--for <duration>`, such as `--for 4h`, sets how long the loop runs. It defaults to `8h`. Check `CronList` for a job whose prompt starts with `/usage-review --tick`.
  - If there is none, create one with `CronCreate`. Use `*/N * * * *` for minutes and `0 */N * * *` for hours, and the prompt `/usage-review --tick`.
  - If there is one with a different interval, replace it.
  - When you create or replace it, save the end time (now plus the duration) in `state.json` as `"loop_until"`.
  - Tell the user the job id, the interval, when it stops (that time, or when the session ends if that's sooner), and that `/usage-review --stop` cancels it sooner. Then go to step 3.

## 2. Skip quiet ticks

If `state.json` has a `loop_until` in the past, the loop is over. Delete the job as in `--stop`, remove `loop_until`, reply with one line, such as "Usage review loop ended after 8h.", and stop.

Run the script with `--check`. It prints how many prompts the user typed since the last review. If that's fewer than 5, reply with one line, such as "Usage review: 3 new prompts since 14:30, nothing to review yet.", and stop. Don't run `--mark`, so the prompts carry over to the next tick.

## 3. Gather

1. Run the script with no flags. It prints the window, activity by project, day and hour, responses and tokens per model, `/model` and effort switches, peak context per session, slash commands, tools, tool calls the user rejected, the commands Claude repeats and the tool errors it hits, and up to 150 of the user's prompts. Pass `--hours N` instead when the user asks about a specific period.
2. Read the previous report it names, and `proposals.md`. They tell you what has already been suggested, what the user accepted or declined, and what's still pending.
3. Quota, on a subscription plan only (skip this for API-key or cloud-provider use): the transcripts don't record plan limits, and `/usage` output isn't saved. If `state.json` has no `quota` entry, or it's more than a day old, read `/usage` yourself when the session runs inside Herdr (`$HERDR_PANE_ID` is set):
   1. Find your own pane: `herdr pane list`, matching `agent_session.value` to this session's id. `$HERDR_PANE_ID` can be stale after `/clear`; `herdr pane current` shows the pane id directly.
   2. `herdr pane split --pane <own> --direction down --cwd <a folder Claude Code already trusts, such as the session's working directory> --no-focus`. The new pane id is at `result.pane.pane_id`. Don't start it in `~`: the home folder fails the trust check and `claude` exits.
   3. `herdr pane run <new> "claude --model haiku"`, wait about 10 seconds, then `herdr pane send-text <new> "/usage"` and `herdr pane send-keys <new> enter`, and `herdr pane wait-output <new> --regex '%'`.
   4. `herdr pane read <new> --source visible`, then `herdr pane close <new>`.

   It shows the current session and weekly percentages, their reset times, and what contributes most to usage. Save them in `state.json` as `"quota": "<the numbers, with today's date>"`, and use the contributors list as evidence in the report. Outside Herdr, or if this fails, ask the user once in the report to paste their `/usage` numbers and save those instead. Until there are numbers, don't claim the user is under- or over-using their plan. Say it's unknown.
4. Read the prompts. Look for:
   - **corrections** (no, don't, actually, I said, why did you),
   - **follow-ups that repeat across sessions** ("explain more simply", "did you test it?", "commit and push"),
   - **instructions the user keeps retyping**,
   - **sessions that were restarted, interrupted, or switched model mid-task**.

   To see what Claude did just before a prompt, grep the transcript for it under `~/.claude/projects/*/<session id>*.jsonl`.
5. Read what Claude ran, under "Repeated commands" and "Tool errors". A command shape Claude retypes across many sessions, especially with small variations, is a script candidate. An error that repeats usually points at a missing instruction, such as reading a schema before querying, or a wrapper with the right flags. This needs a few days of data. On a tick, do it at most once a day: run the script with `--commands-hours 168`, and record the date in `state.json` as `"commands_reviewed"`.
6. Read the config those patterns point at:
   - the global `~/.claude/CLAUDE.md`;
   - the `CLAUDE.md` files in the projects listed under "by project", including nested ones under the directories the sessions worked in;
   - memory in `memory/` inside the project's folder under `~/.claude/projects/`, the one named after the project path;
   - `~/.claude/settings.json` and each project's `.claude/settings.json`;
   - agents, skills and commands in `~/.claude/` and the projects' `.claude/`.

## 4. Report

Keep it short. Use one numbered list across both sections, so the user can reply "do 3".

**What changed:** at most three lines comparing this window with the previous report, such as volume, model mix, context size or switching. On a tick, cover only what's new since the last report.

**Suggestions:** advice about habits, with no file edit, covering:

- **prompts:** what the user could say up front to save a round trip;
- **model and effort:** whether the choices fit the work, and whether frequent switching should become a default;
- **context:** sessions that ran long and should have been cleared or delegated;
- **plan use:** idle hours, and work that could run in parallel, on a schedule, or in the background. Weigh this against the quota when it's known.

**Proposed edits:** concrete changes to files, each shown as a small diff with:

- the file's path;
- the evidence, meaning the prompts that justify it, each with a date and session id prefix;
- what it saves.

Candidates:

- **CLAUDE.md, global or project**: add a rule the user keeps restating, reword one that's being ignored, or delete one that's stale or never comes into play.
- **Memory**: delete or update memories that are out of date, such as test data that's been cleaned up, a finished project, or facts that no longer hold. Check it's really out of date before proposing it.
- **settings.json**: a default model or effort the user keeps switching to. For permission prompts the user keeps approving, suggest `/fewer-permission-prompts` if it's available, instead of writing the allowlist here.
- **Agents, skills and commands**: a new agent for delegation the user keeps asking for by hand, or a fix to a skill the user keeps correcting after it runs.
- **Hooks**: for a rule that's already written down and still broken. A hook enforces it, where an instruction only advises.
- **Scripts**: a command Claude retypes by hand across sessions becomes a script in the repo's scripts folder, plus one line in that repo's CLAUDE.md pointing to it. Agents won't find it otherwise. When the gain is unclear, offer to measure it: run the same task in subagents with and without the script, and compare time, tool calls and tokens.

Rules for proposals:

- **Repetition first.** Propose a new rule only when its pattern shows up at least 3 times, in at least 2 sessions. Removals and memory cleanups need one piece of verified evidence.
- **Don't repeat yourself.** Skip anything `proposals.md` marks declined, unless there's new evidence, and then say what's new. Pending ones go under one line: "Still open: 4, 7".
- **Smallest change.** Prefer editing an existing line to adding one. Don't propose a rule the file already has. If it's being ignored, propose a rewording or a hook.
- **At most 5 proposals per report.** Rank them by how much they would save.

End the report with "Reply with the numbers to apply."

Then save the report to `~/.local/state/usage-review/reports/<YYYY-MM-DD-HHMM>.md`. Append each new proposal to `proposals.md` as `- <date> #<n> <file>: <one line> — pending`. Run the script with `--mark`.

## 5. Apply

Change nothing until the user picks numbers. For each picked proposal:

- **Follow the repo's rules.** If the file is in a git repo, follow that repo's and the user's instructions for changes, such as working in a worktree, a branch-naming rule, or opening a PR. If a repo the user shares with a team has no rules of its own, open a draft PR there, not a direct edit. Files outside git, like memory, are edited in place.
- **Update the log.** Mark the proposal `accepted` or `declined` in `proposals.md`. Proposals the user passes over stay `pending`.
- **Say what was applied, and where:** the file, the branch or the PR link.
