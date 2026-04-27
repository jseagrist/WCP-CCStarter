#!/usr/bin/env bash
# Stop hook: scan recent Claude Code state for sensitive topics
# and report. Does NOT auto-delete — surfaces findings so the user decides.
#
# Scope: projects, plans, paste-cache, tasks, history.
# Output: appends findings to ~/.claude/sensitive-audit.log and stderr.

set -euo pipefail

TOPICS_FILE="${HOME}/.claude/sensitive-topics.txt"
AUDIT_LOG="${HOME}/.claude/sensitive-audit.log"
[[ -f "$TOPICS_FILE" ]] || exit 0

PATTERNS=$(grep -vE '^[[:space:]]*(#|$)' "$TOPICS_FILE" | paste -sd'|' -)
[[ -z "$PATTERNS" ]] && exit 0

SCAN_DIRS=(
  "${HOME}/.claude/projects"
  "${HOME}/.claude/plans"
  "${HOME}/.claude/paste-cache"
  "${HOME}/.claude/tasks"
)

FOUND=0
{
  echo "=== sensitive-session-scrub $(date -Iseconds) ==="
  for dir in "${SCAN_DIRS[@]}"; do
    [[ -d "$dir" ]] || continue
    while IFS= read -r match; do
      [[ -z "$match" ]] && continue
      echo "  HIT: $match"
      FOUND=1
    done < <(grep -rliE -- "$PATTERNS" "$dir" 2>/dev/null || true)
  done
  if [[ -f "${HOME}/.claude/history.jsonl" ]]; then
    count=$(grep -ciE -- "$PATTERNS" "${HOME}/.claude/history.jsonl" || true)
    [[ "$count" -gt 0 ]] && { echo "  HIT: history.jsonl ($count lines)"; FOUND=1; }
  fi
  if [[ "$FOUND" -eq 0 ]]; then
    echo "  clean"
  else
    echo "  ACTION: review files above and remove sensitive content"
  fi
} | tee -a "$AUDIT_LOG" >&2

exit 0
