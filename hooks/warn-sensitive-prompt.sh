#!/usr/bin/env bash
# UserPromptSubmit hook: emit a system warning when the user prompt matches
# any pattern in ~/.claude/sensitive-topics.txt. Does NOT block — exit 0.
# The warning goes to stderr and is surfaced to Claude as context so Claude
# knows to refuse persistence (no committing, no writes, no transcripts).

set -euo pipefail

TOPICS_FILE="${HOME}/.claude/sensitive-topics.txt"
[[ -f "$TOPICS_FILE" ]] || exit 0

INPUT=$(cat)
PROMPT=$(echo "$INPUT" | jq -r '.prompt // empty')
[[ -z "$PROMPT" ]] && exit 0

HITS=()
while IFS= read -r pattern; do
  [[ -z "$pattern" ]] && continue
  [[ "$pattern" =~ ^[[:space:]]*# ]] && continue
  if printf '%s' "$PROMPT" | grep -qiE -- "$pattern"; then
    HITS+=("$pattern")
  fi
done < "$TOPICS_FILE"

if [[ ${#HITS[@]} -gt 0 ]]; then
  printf 'SENSITIVE-TOPIC WARNING: prompt mentions %s. Do not write to files, do not commit, do not paste into transcripts, do not include in plans or memory. Ephemeral response only.\n' \
    "$(IFS=,; echo "${HITS[*]}")" >&2
fi

exit 0
