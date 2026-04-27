#!/bin/bash
# enforce-config-protection.sh — PreToolUse hook
# Hard-denies Edit/Write to protected config files BEFORE the permission prompt appears.
# Claude cannot autonomously modify its own instructions or permissions.

INPUT=$(cat)
FILE_PATH=$(echo "$INPUT" | jq -r '.tool_input.file_path // empty')

[ -z "$FILE_PATH" ] && exit 0

PROTECTED_FILES=(
  "${HOME}/.claude/CLAUDE.md"
  "${HOME}/.claude/settings.json"
  "${HOME}/.claude/settings.local.json"
  "${HOME}/.claude/hooks/enforce-config-protection.sh"
  "${HOME}/.claude/hooks/enforce-config-protection-ask.sh"
)

# Also protect any project-level CLAUDE.md
BASENAME=$(basename "$FILE_PATH")
DIRNAME=$(dirname "$FILE_PATH")
if [ "$BASENAME" = "CLAUDE.md" ] && [ -d "$DIRNAME/.claude" -o -f "$DIRNAME/.git/HEAD" ]; then
  jq -n '{
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecision: "deny",
      permissionDecisionReason: "BLOCKED: Protected config file. Claude cannot autonomously modify its own instructions or permissions. Request user to make changes manually or approve a specific proposed edit."
    }
  }'
  exit 0
fi

for PROTECTED in "${PROTECTED_FILES[@]}"; do
  if [ "$FILE_PATH" = "$PROTECTED" ]; then
    jq -n '{
      hookSpecificOutput: {
        hookEventName: "PreToolUse",
        permissionDecision: "deny",
        permissionDecisionReason: "BLOCKED: Protected config file. Claude cannot autonomously modify its own instructions or permissions. Request user to make changes manually or approve a specific proposed edit."
      }
    }'
    exit 0
  fi
done

exit 0
