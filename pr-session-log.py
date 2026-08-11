#!/usr/bin/env python3
"""
PostToolUse (Bash) hook: record every Claude session that *touches* a PR, and
keep an Obsidian-visible Markdown view in sync.

A session "touches" a PR when it runs `git push` on the PR's branch, or a
`gh pr create/edit/ready/merge/comment/...` command for it. On such a call
this hook upserts a record into the touch log:

    ~/.claude/pr-sessions/_sessions.jsonl   (raw data)

and re-renders a human-readable Markdown view (Obsidian-friendly):

    ~/.claude/pr-sessions/pr-sessions.md    (the view)

Paths are overridable via PR_SESSION_DIR, or individually via
PR_SESSION_INDEX / PR_SESSION_VIEW / PR_SESSION_ENTRIES. Deduped to one
record per (session_id, repo, branch); a later `gh pr` that reveals the PR
number fills it into the existing record. Never edits anything on GitHub,
never breaks the tool pipeline (always exits 0).

Run `python3 pr-session-log.py --render` to rebuild the view on demand.
"""
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

DATA_DIR = os.environ.get("PR_SESSION_DIR") or os.path.expanduser(
    "~/.claude/pr-sessions"
)
INDEX = os.environ.get("PR_SESSION_INDEX") or os.path.join(DATA_DIR, "_sessions.jsonl")
VIEW = os.environ.get("PR_SESSION_VIEW") or os.path.join(DATA_DIR, "pr-sessions.md")
ENTRIES_DIR = os.environ.get("PR_SESSION_ENTRIES") or os.path.join(DATA_DIR, "entries")

TOUCH_RE = re.compile(
    r"\bgit\s+push\b|\bgh\s+pr\s+(create|edit|ready|merge|comment|close|reopen|review)\b"
)
PR_URL_RE = re.compile(r"https://github\.com/([^/\s]+/[^/\s]+)/pull/(\d+)")
PR_NUM_ARG_RE = re.compile(r"\bgh\s+pr\s+\w+\s+(\d+)\b")


def _run(args, cwd):
    try:
        return subprocess.run(
            args, cwd=cwd, capture_output=True, text=True, timeout=5
        ).stdout.strip()
    except Exception:
        return ""


def _repo_slug(cwd):
    url = _run(["git", "remote", "get-url", "origin"], cwd)
    m = re.search(r"[:/]([^/:]+/[^/]+?)(?:\.git)?/?$", url)
    return m.group(1) if m else ""


def _action(command):
    if re.search(r"\bgh\s+pr\s+create\b", command):
        return "pr-create"
    m = re.search(r"\bgh\s+pr\s+(\w+)\b", command)
    if m:
        return "pr-" + m.group(1)
    if re.search(r"\bgit\s+push\b", command):
        return "push"
    return "touch"


def _load(path):
    rows = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except Exception:
                        pass
    return rows


def _write_all(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def _grouped():
    """Collapse the touch log into one entry per (repo, branch)."""
    groups = {}
    for r in _load(INDEX):
        key = (r.get("repo", ""), r.get("branch", ""))
        g = groups.setdefault(key, {"sessions": [], "pr": None, "last": ""})
        sid = r.get("session_id")
        if sid and sid not in g["sessions"]:
            g["sessions"].append(sid)
        if r.get("pr") and not g["pr"]:
            g["pr"] = r["pr"]
        at = r.get("at", "")
        if at > g["last"]:
            g["last"] = at
    return groups


def _slug(repo, branch):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", f"{repo}/{branch}".replace("/", "__"))


def render_entries():
    """Write one note per (repo, branch) so the Obsidian Base has rows.

    Written only when content changes (keeps the vault's auto-commit quiet).
    """
    try:
        os.makedirs(ENTRIES_DIR, exist_ok=True)
    except Exception:
        return
    for (repo, branch), g in _grouped().items():
        pr = g["pr"]
        last_h = g["last"].replace("T", " ").replace("Z", "")[:16] or "?"
        fm = ["---", "type: pr-session", f"repo: {repo}", f"branch: {branch}"]
        if pr:
            fm += [f"pr: {pr}", f"url: https://github.com/{repo}/pull/{pr}"]
        fm.append("sessions:")
        fm += [f"  - {s}" for s in g["sessions"]]
        fm += [f"session_count: {len(g['sessions'])}", f"last_touch: {g['last']}", "tags: [pr-session]", "---"]
        if pr:
            head = f"PR: [#{pr}](https://github.com/{repo}/pull/{pr}) · {len(g['sessions'])} session(s) · last touch {last_h}"
            resume = f"Resume: `claude --from-pr {pr}`  (or `pr-sessions {pr}`)"
        else:
            head = f"No PR yet · {len(g['sessions'])} session(s) · last touch {last_h}"
            resume = f"Resume: `pr-sessions --branch {branch}`"
        body = [f"# {repo} · {branch}", "", head, "", "Sessions (oldest first):"]
        body += [f"- `{s}`" for s in g["sessions"]]
        body += ["", resume, ""]
        content = "\n".join(fm) + "\n\n" + "\n".join(body) + "\n"
        path = os.path.join(ENTRIES_DIR, _slug(repo, branch) + ".md")
        try:
            if os.path.exists(path) and open(path, encoding="utf-8").read() == content:
                continue
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(content)
        except Exception:
            pass


def render_view():
    """Rebuild the Markdown view from the touch log (grouped by repo+branch)."""
    rows = _load(INDEX)
    groups = {}
    for r in rows:
        key = (r.get("repo", ""), r.get("branch", ""))
        g = groups.setdefault(key, {"sessions": [], "pr": None, "last": ""})
        sid = r.get("session_id")
        if sid and sid not in g["sessions"]:
            g["sessions"].append(sid)
        if r.get("pr") and not g["pr"]:
            g["pr"] = r["pr"]
        at = r.get("at", "")
        if at > g["last"]:
            g["last"] = at
    items = sorted(groups.items(), key=lambda kv: kv[1]["last"], reverse=True)
    now = (
        datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )
    out = [
        "---",
        "type: pr-sessions",
        f"updated: {now}",
        "tags: [pr, sessions]",
        "---",
        "",
        "# PR ↔ Claude sessions",
        "",
        "Which Claude Code session(s) touched each PR or branch. Auto-maintained by "
        "the `pr-session-log` hook on every `git push` / `gh pr *`. Raw data: "
        "`_sessions.jsonl`. Full ids and resume commands: `pr-sessions <number>`.",
        "",
        f"{len(items)} branch(es) tracked, {sum(len(g['sessions']) for _, g in items)} session-touches.",
        "",
        "| Last touch | PR | Repo | Branch | Sessions |",
        "|---|---|---|---|---|",
    ]
    for (repo, branch), g in items:
        pr = g["pr"]
        pr_cell = f"[#{pr}](https://github.com/{repo}/pull/{pr})" if pr else "(no PR yet)"
        last = (g["last"].replace("T", " ").replace("Z", "")[:16]) or "?"
        sess = ", ".join(f"`{s[:8]}`" for s in g["sessions"]) or "?"
        out.append(f"| {last} | {pr_cell} | {repo} | `{branch}` | {len(g['sessions'])}: {sess} |")
    out.append("")
    try:
        os.makedirs(os.path.dirname(VIEW), exist_ok=True)
        with open(VIEW, "w", encoding="utf-8") as fh:
            fh.write("\n".join(out) + "\n")
    except Exception:
        pass
    render_entries()


def main():
    if "--render" in sys.argv:
        render_view()
        return

    try:
        payload = json.loads(sys.stdin.read())
    except Exception:
        return
    if payload.get("tool_name") != "Bash":
        return

    command = (payload.get("tool_input") or {}).get("command", "") or ""
    if not TOUCH_RE.search(command):
        return

    cwd = payload.get("cwd") or os.getcwd()
    repo = _repo_slug(cwd)
    branch = _run(["git", "branch", "--show-current"], cwd)
    if not repo or not branch:
        return

    session_id = payload.get("session_id") or os.environ.get(
        "CLAUDE_CODE_SESSION_ID", ""
    )
    if not session_id:
        return

    pr = None
    blob = json.dumps(payload.get("tool_response", ""))
    m = PR_URL_RE.search(blob) or PR_NUM_ARG_RE.search(command)
    if m:
        pr = int(m.group(m.lastindex))

    rows = _load(INDEX)
    existing = next(
        (
            r
            for r in rows
            if r.get("session_id") == session_id
            and r.get("repo") == repo
            and r.get("branch") == branch
        ),
        None,
    )
    if existing is not None:
        # Same session+branch already logged; only act if we can now fill the PR number.
        if pr and not existing.get("pr"):
            existing["pr"] = pr
            try:
                _write_all(INDEX, rows)
            except Exception:
                return
            render_view()
        return

    record = {
        "repo": repo,
        "branch": branch,
        "session_id": session_id,
        "pr": pr,
        "action": _action(command),
        "transcript_path": payload.get("transcript_path", ""),
        "at": datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
    }
    try:
        os.makedirs(os.path.dirname(INDEX), exist_ok=True)
        with open(INDEX, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        return
    render_view()


if __name__ == "__main__":
    try:
        main()
    finally:
        sys.exit(0)
