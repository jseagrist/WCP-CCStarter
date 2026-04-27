#!/usr/bin/env bash
# PostToolUse hook: block Bash commands that output vault secrets.
# Reads the tool result from stdin (JSON), checks if output contains
# patterns that look like leaked credentials.
#
# Exit 0 = allow, exit 2 = block with BLOCKED message on stderr.

set -euo pipefail

INPUT=$(cat)
TOOL_NAME=$(echo "$INPUT" | jq -r '.tool_name // empty')
STDOUT=$(echo "$INPUT" | jq -r '.tool_output // empty')

[[ "$TOOL_NAME" != "Bash" ]] && exit 0
[[ -z "$STDOUT" ]] && exit 0

if echo "$STDOUT" | grep -qiP '(password|secret|token|api.key|credential)'; then
  LINE_COUNT=$(echo "$STDOUT" | wc -l)
  if [[ "$LINE_COUNT" -le 5 ]]; then
    if ! echo "$STDOUT" | grep -qiP '(not found|error|listing|secrets:|verified|connected|vault)'; then
      echo "BLOCKED: Bash output appears to contain secret values. Never print credentials to chat. Use a temp file or pipe instead." >&2
      exit 2
    fi
  fi
fi

if echo "$STDOUT" | grep -qP '^[A-Za-z0-9@#$%^&*!_.+:;,<>{}()\[\]|/\\~`\x27"-]{6,80}$'; then
  TOOL_INPUT=$(echo "$INPUT" | jq -r '.tool_input // empty')
  if echo "$TOOL_INPUT" | grep -qiP '(get_secret|password|vault|credential|token|api.key)'; then
    echo "BLOCKED: Command fetched a secret and printed it to stdout. Use a temp file or fill directly without printing." >&2
    exit 2
  fi
fi

exit 0
