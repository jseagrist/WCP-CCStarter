#!/usr/bin/env bash
# CCStarter installer — copies CLAUDE.md, hooks, commands, and skills to ~/.claude/
# Safe: backs up existing files, never overwrites without notice.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLAUDE_DIR="${HOME}/.claude"

echo "CCStarter — Claude Code Starter Kit"
echo "===================================="
echo ""

# Create ~/.claude if it doesn't exist
mkdir -p "${CLAUDE_DIR}"

# --- CLAUDE.md ---
if [[ -f "${CLAUDE_DIR}/CLAUDE.md" ]]; then
  echo "[backup] ~/.claude/CLAUDE.md → ~/.claude/CLAUDE.md.bak"
  cp "${CLAUDE_DIR}/CLAUDE.md" "${CLAUDE_DIR}/CLAUDE.md.bak"
fi
cp "${SCRIPT_DIR}/CLAUDE.md" "${CLAUDE_DIR}/CLAUDE.md"
echo "[installed] ~/.claude/CLAUDE.md"

# --- Hooks ---
mkdir -p "${CLAUDE_DIR}/hooks"
for hook in "${SCRIPT_DIR}"/hooks/*.sh; do
  name=$(basename "$hook")
  cp "$hook" "${CLAUDE_DIR}/hooks/${name}"
  chmod +x "${CLAUDE_DIR}/hooks/${name}"
  echo "[installed] ~/.claude/hooks/${name}"
done

# --- Commands (slash commands) ---
mkdir -p "${CLAUDE_DIR}/commands"
for cmd in "${SCRIPT_DIR}"/commands/*.md; do
  name=$(basename "$cmd")
  cp "$cmd" "${CLAUDE_DIR}/commands/${name}"
  echo "[installed] ~/.claude/commands/${name}"
done

# --- Skills ---
if [[ -d "${SCRIPT_DIR}/skills" ]]; then
  mkdir -p "${CLAUDE_DIR}/skills"
  for skill_dir in "${SCRIPT_DIR}"/skills/*/; do
    skill_name=$(basename "$skill_dir")
    # Use rsync if available, otherwise cp -r
    if command -v rsync &>/dev/null; then
      rsync -a --exclude='__pycache__' --exclude='.venv' "$skill_dir" "${CLAUDE_DIR}/skills/${skill_name}/"
    else
      cp -r "$skill_dir" "${CLAUDE_DIR}/skills/${skill_name}/"
      find "${CLAUDE_DIR}/skills/${skill_name}" -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true
    fi
    echo "[installed] ~/.claude/skills/${skill_name}/"
  done
fi

# --- Settings.json (merge hooks config) ---
SETTINGS_FILE="${CLAUDE_DIR}/settings.json"
HOOKS_JSON='{
  "hooks": {
    "PreToolUse": [{
      "matcher": "Bash",
      "hooks": [
        { "type": "command", "command": "~/.claude/hooks/guardrail.sh" }
      ]
    },
    {
      "matcher": "Edit|Write|NotebookEdit",
      "hooks": [
        { "type": "command", "command": "~/.claude/hooks/enforce-config-protection.sh" },
        { "type": "command", "command": "~/.claude/hooks/block-sensitive-content.sh" }
      ]
    }],
    "PostToolUse": [{
      "matcher": "Bash",
      "hooks": [
        { "type": "command", "command": "~/.claude/hooks/block-secret-output.sh" }
      ]
    }],
    "UserPromptSubmit": [{
      "hooks": [
        { "type": "command", "command": "~/.claude/hooks/warn-sensitive-prompt.sh" }
      ]
    }],
    "PermissionRequest": [{
      "matcher": "Edit|Write",
      "hooks": [
        { "type": "command", "command": "~/.claude/hooks/enforce-config-protection-ask.sh" }
      ]
    }],
    "Stop": [{
      "hooks": [
        { "type": "command", "command": "~/.claude/hooks/sensitive-session-scrub.sh" }
      ]
    }]
  }
}'

if [[ -f "$SETTINGS_FILE" ]]; then
  # Check if hooks already configured
  if jq -e '.hooks' "$SETTINGS_FILE" &>/dev/null; then
    echo ""
    echo "[warn] ~/.claude/settings.json already has a 'hooks' section."
    echo "       Skipping hooks config to avoid overwriting your existing setup."
    echo "       To manually merge, see the hooks config in this repo's README."
  else
    # Merge hooks into existing settings
    jq -s '.[0] * .[1]' "$SETTINGS_FILE" <(echo "$HOOKS_JSON") > "${SETTINGS_FILE}.tmp"
    mv "${SETTINGS_FILE}.tmp" "$SETTINGS_FILE"
    echo "[merged] hooks config into ~/.claude/settings.json"
  fi
else
  echo "$HOOKS_JSON" | jq '.' > "$SETTINGS_FILE"
  echo "[created] ~/.claude/settings.json with hooks config"
fi

echo ""
echo "Done! Installed:"
echo "  - CLAUDE.md (global directives)"
echo "  - 7 security hooks (incl. universal guardrail)"
echo "  - 3 slash commands (/session-start, /checkpoint, /push)"
echo "  - 6 skills (/pdf, /excalidraw-diagram, /autoloop, /firecrawl, /yt-search, /notebooklm)"
echo ""
echo "Optional next steps:"
echo "  1. Edit the System section in ~/.claude/CLAUDE.md with your host/user info"
echo "  2. Create ~/.claude/sensitive-topics.txt with regex patterns for sensitive content"
echo "  3. Run 'claude' and try /session-start in any git repo"
echo ""
