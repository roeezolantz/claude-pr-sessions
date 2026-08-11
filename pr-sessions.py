#!/usr/bin/env python3
"""
Look up which Claude Code session(s) touched a PR.

Reads the touch log written by the pr-session-log hook:
    ~/.claude/pr-sessions/_sessions.jsonl   (override: PR_SESSION_DIR / PR_SESSION_INDEX)

Usage:
    pr-sessions <pr-number>            # e.g. pr-sessions 779
    pr-sessions <owner/repo> <number>  # disambiguate if a number repeats across repos
    pr-sessions --branch <branch>      # look up by branch name instead

For each touching session it prints the id, first action, timestamp, and
ready-to-run resume commands. Sessions are ordered oldest-first, so the first
line is the session that opened the PR.
"""
import json
import os
import sys

DATA_DIR = os.environ.get("PR_SESSION_DIR") or os.path.expanduser(
    "~/.claude/pr-sessions"
)
INDEX = os.environ.get("PR_SESSION_INDEX") or os.path.join(DATA_DIR, "_sessions.jsonl")


def load():
    if not os.path.exists(INDEX):
        sys.exit(f"no touch log yet at {INDEX}")
    rows = []
    with open(INDEX, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    return rows


def resolve(rows, repo, number, branch):
    """Return every session that touched the PR, oldest first, deduped."""
    if branch:
        keys = {(r["repo"], r["branch"]) for r in rows if r["branch"] == branch}
    else:
        # Branches whose records name this PR number (optionally scoped to repo).
        keys = {
            (r["repo"], r["branch"])
            for r in rows
            if r.get("pr") == number and (repo is None or r["repo"] == repo)
        }
    hits = [r for r in rows if (r["repo"], r["branch"]) in keys]
    hits.sort(key=lambda r: r.get("at", ""))
    seen, out = set(), []
    for r in hits:
        if r["session_id"] not in seen:
            seen.add(r["session_id"])
            out.append(r)
    return out


def main(argv):
    branch = repo = number = None
    if len(argv) == 2 and argv[0] == "--branch":
        branch = argv[1]
    elif len(argv) == 2:
        repo = argv[0]
        number = int(argv[1])
    elif len(argv) == 1 and argv[0].isdigit():
        number = int(argv[0])
    else:
        sys.exit(__doc__.strip())

    rows = load()
    hits = resolve(rows, repo, number, branch)
    if not hits:
        what = f"branch {branch}" if branch else f"PR #{number}"
        print(f"No recorded sessions for {what}.")
        if number:
            print(f"(If it predates the hook, try native resolution: claude --from-pr {number})")
        return

    label = branch or f"#{number}"
    print(f"{len(hits)} session(s) touched {label}:\n")
    for r in hits:
        print(f"  {r['session_id']}  {r.get('action','?'):9}  {r.get('at','?')}  ({r['repo']} {r['branch']})")
    print()
    n = hits[0].get("pr") or number
    if n:
        print(f"  resume (native):  claude --from-pr {n}")
    print(f"  resume (opener):  claude --resume {hits[0]['session_id']}")


if __name__ == "__main__":
    main(sys.argv[1:])
