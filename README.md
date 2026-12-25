# PR Patrol

[简体中文](README.zh-CN.md)

A read-only inbox for pull requests **you authored** across GitHub.com. One skill runs in Codex and Claude Code. It highlights actionable feedback, conflicts, CI trouble and dependencies so you can decide what to do next.

Every patrol writes a self-contained Chinese-language HTML dashboard to `~/.pr-patrol/<login>.html`. Open the file directly in a browser and reload after a scan. The same report covers every open PR on the first, manual and scheduled runs. Search, filter, sort within groups, and expand rows for evidence and notes. Paused work stays visible. Only priority recommendations are limited to three.

## Install

Use Python 3.10+ and GitHub CLI authenticated to GitHub.com. Check with `gh auth status`. No additional Python packages or API keys are needed. Clone into either personal skill directory, or both. Skip an existing installation.

```sh
git clone https://github.com/cumin777/pr-patrol.git ~/.codex/skills/pr-patrol
git clone https://github.com/cumin777/pr-patrol.git ~/.claude/skills/pr-patrol
```

Start a fresh session. Ask Codex `$pr-patrol show my open PRs` or Claude Code `/pr-patrol`. For a quick terminal check, run these commands from the repository. Substitute your login and PR URL. Use `python3` if needed.

```sh
python -X utf8 scripts/scan.py
python -X utf8 scripts/scan.py --account YOUR_LOGIN --dashboard --record
python -X utf8 scripts/scan.py --account YOUR_LOGIN note https://github.com/OWNER/REPO/pull/42 "Test on revision B"
python -X utf8 scripts/scan.py --account YOUR_LOGIN snooze https://github.com/OWNER/REPO/pull/42 2030-01-15
python -X utf8 scripts/scan.py --account YOUR_LOGIN ignore https://github.com/OWNER/REPO/pull/42
python -X utf8 scripts/scan.py --account YOUR_LOGIN resume https://github.com/OWNER/REPO/pull/42
```

## Schedule once

Choose **one** local scheduler. In Codex Automations or Claude Desktop scheduled tasks, create a recurring task for Monday through Friday at 10 AM local time. Set its folder to the installed skill directory. Replace YOUR_LOGIN in the prompt below. Installing the skill alone never creates a schedule.

> Read SKILL.md and run python -X utf8 scripts/scan.py --account YOUR_LOGIN --dashboard --record. Refine priority advice according to SKILL.md. Always link the complete local board and include the totals. Report failures. Never act on a PR.

Keep the local scheduler and machine available. Weekdays follow the local calendar without holiday adjustments. Manual and scheduled patrols share the same checkpoint. Omit --record for a preview. Plain scan.py returns JSON only. The legacy --changes option filters JSON only and cannot be combined with --dashboard. The first recorded run establishes a baseline. Subsequent runs compare commits, review and CI status, active feedback, open prerequisites and aging. Inactivity starts at 30 days. Snoozes return on the first scan on or after their date.

## Scope and privacy

- The scanner runs fixed GitHub GraphQL queries via `gh`. It never checks out code or sends mutations. Your agent receives JSON including selected PR excerpts, possibly from private repositories. Use a trusted session.
- State is shared by both clients in `~/.pr-patrol/<login>.json`. Set `PR_PATROL_HOME` to choose another directory outside the repository. Local state includes URLs, commit IDs, status, feedback links, notes and snoozes. Scan output includes additional text. Keep the HTML, state and scan output private. Explicit mentions of other open PRs in descriptions are shown separately from dependencies. Use a single scheduled writer.
- Open PRs are paginated. Each item samples 12 recent conversation comments, 12 reviews and 50 latest review threads. `limited` marks clipped windows. Same-repository dependency hints match explicit phrases such as “depends on #42” against your open PRs. A disappearance needs verification. A status change alone cannot prove a failure's cause.
- Run the offline tests with `python -m unittest discover -s tests`. Remove the scheduled task before uninstalling. Remove the account JSON and HTML files separately if you want to forget your local history.
