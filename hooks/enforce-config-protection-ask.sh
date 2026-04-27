#!/bin/bash
# enforce-config-protection-ask.sh — PermissionRequest hook
# Belt-and-suspenders: auto-denies permission dialogs for protected files.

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

for PROTECTED in "${PROTECTED_FILES[@]}"; do
  if [ "$FILE_PATH" = "$PROTECTED" ]; then
    jq -n '{
      hookSpecificOutput: {
        hookEventName: "PermissionRequest",
        behavior: "deny",
        message: "Config self-modification blocked by policy"
      }
    }'
    exit 0
  fi
done

exit 0
