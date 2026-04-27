#!/usr/bin/env bash
# PreToolUse hook: block Write/Edit/NotebookEdit calls whose content matches
# any pattern in ~/.claude/sensitive-topics.txt.
#
# Reads tool call JSON from stdin. Exit 0 = allow, exit 2 = block.

set -euo pipefail

TOPICS_FILE="${HOME}/.claude/sensitive-topics.txt"
[[ -f "$TOPICS_FILE" ]] || exit 0

INPUT=$(cat)
TOOL=$(echo "$INPUT" | jq -r '.tool_name // empty')

case "$TOOL" in
  Write|Edit|NotebookEdit) ;;
  *) exit 0 ;;
esac

PAYLOAD=$(echo "$INPUT" | jq -r '
  .tool_input // {} |
  [.file_path, .old_string, .new_string, .content, .new_source, .old_source] |
  map(select(. != null)) |
  join("\n")
')

[[ -z "$PAYLOAD" ]] && exit 0

while IFS= read -r pattern; do
  [[ -z "$pattern" ]] && continue
  [[ "$pattern" =~ ^[[:space:]]*# ]] && continue
  if printf '%s' "$PAYLOAD" | grep -qiE -- "$pattern"; then
    echo "BLOCKED: ${TOOL} payload matches sensitive pattern: '${pattern}'" >&2
    echo "  Registry: ${TOPICS_FILE}" >&2
    echo "  Remove the content or, if this is intentional and approved, edit the registry." >&2
    exit 2
  fi
done < "$TOPICS_FILE"

exit 0
