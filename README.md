# claude-pr-sessions

**Which Claude Code session touched which PR?**

A tiny [Claude Code hook](https://docs.claude.com/en/docs/claude-code/hooks) that records every session that pushes to a branch or runs `gh pr ...`, and keeps a human-readable Markdown table in sync. When you come back to a PR days later, you instantly know which session(s) to resume.

```
| Last touch       | PR                | Repo            | Branch                  | Sessions                  |
| ---------------- | ----------------- | --------------- | ----------------------- | ------------------------- |
| 2026-08-11 10:21 | (no PR yet)       | acme/backend    | `feat/rate-limiter`     | 3: `97e0ced3`, `2729afaa` |
| 2026-08-09 13:42 | #846              | acme/backend    | `feat/verify-inputs`    | 5: `09f18f2a`, ...        |
```

## How it works

- A `PostToolUse` hook fires after every Bash command Claude runs.
- If the command is a `git push` or `gh pr create/edit/ready/merge/comment/close/reopen/review`, it records `(repo, branch, session_id, pr_number, timestamp)` to a JSONL log.
- The PR number is captured from the `gh` output URL (or backfilled later, when a subsequent `gh pr` command reveals it).
- It then re-renders `pr-sessions.md` — the table above — plus one small note per branch (nice for Obsidian Bases / Dataview).
- Runs async, dedupes per (session, repo, branch), and always exits 0 so it can never break your tool pipeline.

## Install

```bash
git clone https://github.com/roeezolantz/claude-pr-sessions.git
cd claude-pr-sessions
./install.sh
```

This copies the scripts to `~/.claude/hooks/`, registers the hook in `~/.claude/settings.json` (idempotent — safe to re-run), and symlinks the `pr-sessions` CLI into `~/.local/bin`.

Requirements: Claude Code, Python 3.8+, `git`. `gh` recommended (PR numbers are extracted from its output).

## Usage

Nothing to do — it logs automatically. To look up a PR:

```bash
pr-sessions 846                  # sessions that touched PR #846
pr-sessions acme/backend 846     # scope by repo if numbers collide
pr-sessions --branch feat/foo    # look up by branch (no PR yet)
```

Output includes ready-to-run resume commands (`claude --resume <session-id>`).

Rebuild the Markdown view on demand:

```bash
python3 ~/.claude/hooks/pr-session-log.py --render
```

## Where the data lives

Default: `~/.claude/pr-sessions/`

| File | What |
| --- | --- |
| `_sessions.jsonl` | raw touch log (append-only, source of truth) |
| `pr-sessions.md` | the rendered table |
| `entries/*.md` | one note per (repo, branch), with frontmatter |

### Obsidian users

Point the output at your vault and the table becomes a live note:

```json
// in ~/.claude/settings.json → "env"
{
  "PR_SESSION_DIR": "/path/to/vault/pr-sessions"
}
```

Or override files individually with `PR_SESSION_INDEX`, `PR_SESSION_VIEW`, `PR_SESSION_ENTRIES`. The per-branch entries carry frontmatter (`repo`, `branch`, `pr`, `sessions`, `last_touch`) so they work with Dataview and Obsidian Bases out of the box.

## Uninstall

Remove the hook entry from `~/.claude/settings.json`, then:

```bash
rm ~/.claude/hooks/pr-session-log.py ~/.claude/hooks/pr-sessions.py ~/.local/bin/pr-sessions
rm -rf ~/.claude/pr-sessions   # your data
```

## License

MIT
