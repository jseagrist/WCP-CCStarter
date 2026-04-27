#!/bin/bash
# guardrail.sh — Universal safety guardrail for Claude Code.
# PreToolUse hook on Bash. Reads tool call JSON from stdin.
# Exit 0 = allow, exit 2 = block (message on stderr shown to Claude).
#
# Blocks destructive system commands that Claude should never run autonomously.
# Project-specific rules should be added to a project-level guardrail.

set -euo pipefail

INPUT=$(cat)
COMMAND=$(echo "$INPUT" | jq -r '.tool_input.command // empty')

[ -z "$COMMAND" ] && exit 0

block() {
  echo "GUARDRAIL BLOCKED: $1" >&2
  [ -n "${2:-}" ] && echo "  → $2" >&2
  exit 2
}

# Git commit/tag messages contain arbitrary text — skip content-matching rules.
IS_GIT_MSG=false
echo "$COMMAND" | grep -qP 'git\s+(commit|tag)\s' && IS_GIT_MSG=true

# ─── RULE 1: No sudo ───
if ! $IS_GIT_MSG && echo "$COMMAND" | grep -qP '(?<!\w)sudo\s'; then
  block "sudo detected." \
        "Claude should never escalate privileges. Ask the user to run the command themselves."
fi

# ─── RULE 2: No force-push ───
if ! $IS_GIT_MSG && echo "$COMMAND" | grep -qP 'git\s+push\s+.*(-f\b|--force\b|--force-with-lease\b)'; then
  block "Force-push detected." \
        "Never force-push. If push fails due to divergence, pull and resolve."
fi

# ─── RULE 3: No destructive system commands ───
# Filesystem destruction
if ! $IS_GIT_MSG && echo "$COMMAND" | grep -qP '(mkfs|wipefs)\s'; then
  block "Filesystem format command detected." \
        "Disk formatting must be done by the user, never by Claude."
fi
if ! $IS_GIT_MSG && echo "$COMMAND" | grep -qP 'fdisk\s|parted\s'; then
  block "Partition manipulation detected." \
        "Partition changes must be done by the user, never by Claude."
fi

# dd writing to block devices
if ! $IS_GIT_MSG && echo "$COMMAND" | grep -qP 'dd\s.*of=/dev/'; then
  block "dd writing to block device." \
        "Direct disk writes must be done by the user, never by Claude."
fi

# Redirect to block device
if ! $IS_GIT_MSG && echo "$COMMAND" | grep -qP '>\s*/dev/sd[a-z]|>\s*/dev/nvme|>\s*/dev/vd[a-z]'; then
  block "Redirect to block device." \
        "Direct disk writes must be done by the user, never by Claude."
fi

# ─── RULE 4: No system control ───
if ! $IS_GIT_MSG && echo "$COMMAND" | grep -qP '(?<!\w)(shutdown|reboot|halt|poweroff|init\s+[06])\b'; then
  block "System shutdown/reboot command." \
        "System control must be done by the user, never by Claude."
fi

# ─── RULE 5: No catastrophic process kills ───
if ! $IS_GIT_MSG && echo "$COMMAND" | grep -qP 'kill\s+(-9\s+)?1\b|kill\s+-9\s+-1\b|killall\s+-9\s'; then
  block "Catastrophic kill command (init/all processes)." \
        "Killing init or all processes must be done by the user if truly intended."
fi

# ─── RULE 6: No chmod 777 ───
if ! $IS_GIT_MSG && echo "$COMMAND" | grep -qP 'chmod\s+777\b'; then
  block "chmod 777 detected." \
        "World-writable permissions are a security hole. Use specific permissions (755, 644, etc.)."
fi

# ─── RULE 7: No fork bombs ───
if ! $IS_GIT_MSG && echo "$COMMAND" | grep -qP ':\(\)\s*\{.*:\|:.*\}'; then
  block "Fork bomb pattern detected." \
        "This will exhaust the process table and crash the system."
fi

# ─── RULE 8: No flushing firewall rules ───
if ! $IS_GIT_MSG && echo "$COMMAND" | grep -qP 'iptables\s+-F\s*$|iptables\s+--flush\s*$|nft\s+flush\s+ruleset'; then
  block "Firewall flush detected." \
        "Flushing all firewall rules can lock you out of SSH. Must be done by the user."
fi

# ─── RULE 9: No rm -rf on root or home ───
if ! $IS_GIT_MSG && echo "$COMMAND" | grep -qP 'rm\s+(-rf|-fr)\s+(/\s|/\*|~\s|~/\s|\$HOME\s|\$HOME/)'; then
  block "rm -rf on root or home directory." \
        "Catastrophic deletion. Must be done by the user if truly intended."
fi

# ─── RULE 10: No reading secret files without redaction ───
SECRET_FILE_PATTERNS='(\.env\b|credentials|\.key\b|\.pem\b|\.p12\b|\.pfx\b|\.jks\b|id_rsa|id_ed25519|\.secret|\.token)'
if ! $IS_GIT_MSG && echo "$COMMAND" | grep -qP "(cat|head|tail|less|more)\s+.*${SECRET_FILE_PATTERNS}"; then
  if ! echo "$COMMAND" | grep -qP 'sed\s+.*(\*\*\*|REDACTED|=\.\*/)'; then
    block "Reading secret/credential file without redaction." \
          "Pipe through redaction: sed 's/=.*/=***/' or equivalent. Transcripts are permanent."
  fi
fi

# ─── RULE 11: No echoing secret env vars ───
SECRET_VAR_PATTERNS='(\$\{?(API_KEY|SECRET|TOKEN|PASSWORD|CREDENTIAL|AUTH_TOKEN|ACCESS_KEY|PRIVATE_KEY|DB_PASSWORD|DATABASE_URL)[A-Z_]*\}?)'
if ! $IS_GIT_MSG && echo "$COMMAND" | grep -qP "(echo|printf)\s+.*${SECRET_VAR_PATTERNS}"; then
  if ! echo "$COMMAND" | grep -qP '(>\s*/dev/null|REDACTED|\*\*\*)'; then
    block "Echoing secret environment variable." \
          "Never echo credentials to stdout. Assign to a shell var and use directly."
  fi
fi

# ─── RULE 12: No destructive git operations ───
if ! $IS_GIT_MSG && echo "$COMMAND" | grep -qP 'git\s+reset\s+--hard'; then
  block "git reset --hard." \
        "Destructive operation — discards all uncommitted changes. Pull and resolve conflicts instead."
fi
if ! $IS_GIT_MSG && echo "$COMMAND" | grep -qP 'git\s+clean\s+-[a-z]*f[a-z]*d'; then
  block "git clean -fd." \
        "Nukes all untracked files. Be specific about which files to remove."
fi

# ─── RULE 13: Package install confirmation gate ───
PKG_INSTALL='(pip3?\s+install|npm\s+(install|i|add)\b|yarn\s+(add|install)\b|pnpm\s+(add|install)\b|apt(-get)?\s+install|brew\s+install|cargo\s+install|go\s+(install|get)\b|gem\s+install)'
if echo "$COMMAND" | grep -qP "$PKG_INSTALL"; then
  # Exempt: pip install -e . (local editable), npm ci (lockfile), npm install with no args (lockfile)
  if echo "$COMMAND" | grep -qP 'pip3?\s+install\s+-e\s+\.'; then
    exit 0
  fi
  if echo "$COMMAND" | grep -qP 'npm\s+(ci|install)\s*$'; then
    exit 0
  fi
  jq -n '{
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecision: "ask",
      permissionDecisionReason: "GUARDRAIL: Package install detected. Every new dependency is attack surface. Confirm this is intentional."
    }
  }'
  exit 0
fi

exit 0
