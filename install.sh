#!/usr/bin/env bash
# Installer for claude-pr-sessions.
# - Copies the two scripts into ~/.claude/hooks/
# - Registers the PostToolUse(Bash) hook in ~/.claude/settings.json (idempotent)
# - Symlinks the `pr-sessions` CLI into ~/.local/bin
set -euo pipefail

CLAUDE_DIR="$HOME/.claude"
HOOKS_DIR="$CLAUDE_DIR/hooks"
SETTINGS="$CLAUDE_DIR/settings.json"
BIN_DIR="$HOME/.local/bin"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

mkdir -p "$HOOKS_DIR" "$BIN_DIR"

cp "$SRC_DIR/pr-session-log.py" "$HOOKS_DIR/pr-session-log.py"
cp "$SRC_DIR/pr-sessions.py" "$HOOKS_DIR/pr-sessions.py"
chmod +x "$HOOKS_DIR/pr-session-log.py" "$HOOKS_DIR/pr-sessions.py"
ln -sf "$HOOKS_DIR/pr-sessions.py" "$BIN_DIR/pr-sessions"

python3 - "$SETTINGS" <<'PY'
import json, sys, os

settings_path = sys.argv[1]
settings = {}
if os.path.exists(settings_path):
    with open(settings_path, encoding="utf-8") as fh:
        settings = json.load(fh)

hook_cmd = 'python3 "$HOME/.claude/hooks/pr-session-log.py"'
entry = {"type": "command", "command": hook_cmd, "async": True}

hooks = settings.setdefault("hooks", {})
post = hooks.setdefault("PostToolUse", [])

for matcher in post:
    cmds = matcher.get("hooks", [])
    if any(h.get("command") == hook_cmd for h in cmds):
        print("hook already registered — nothing to do")
        break
    if matcher.get("matcher") == "Bash":
        cmds.append(entry)
        matcher["hooks"] = cmds
        print("added hook to existing Bash matcher")
        break
else:
    post.append({"matcher": "Bash", "hooks": [entry]})
    print("registered new PostToolUse Bash hook")

with open(settings_path, "w", encoding="utf-8") as fh:
    json.dump(settings, fh, indent=2)
    fh.write("\n")
PY

echo
echo "Installed. New Claude Code sessions will log PR touches to ~/.claude/pr-sessions/"
echo "CLI: pr-sessions <pr-number>   (make sure ~/.local/bin is on your PATH)"
