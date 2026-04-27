# /session-start — Verified Session Start

Start every session by reading repo-local state and verifying priorities.

## What to Do

### Step 1: Orient
Read these files in order (skip any that don't exist):
1. `.claude/STATUS.md` — current state, recent actions, next steps
2. `.claude/WORKSTREAMS.md` — active priorities and dependencies

### Step 2: Verify State
For each active workstream:
- Check if the stated `state` is still accurate
- Check if any `next` items have been completed externally
- Flag anything that has changed since last session

### Step 3: Present Verified Brief
```
SESSION START — {date}
━━━━━━━━━━━━━━━━━━━━

CHANGES DETECTED (since last session)
  - [workstream]: [what changed]

ACTIVE PRIORITIES (verified)
  1. [workstream] — [state] (next: ...)
  2. [workstream] — [state]

BLOCKED
  - [workstream] — [blocker]

COMPLETED (since last session)
  - [workstream] — [summary]

What's on the agenda today?
```

### Step 4: Update State
- Correct any `state` fields that were stale
- Update verified dates
- Write changes back to `.claude/STATUS.md` and `.claude/WORKSTREAMS.md`

### Step 5: Ask
End with: "What's on the agenda today?"

## Principles
- **Verify before reporting** — never parrot stale text as current
- **Lead with changes** — most important thing is what moved since last time
- **Brief, not verbose** — 30-second orientation, not a 5-minute report
- **Repo-local only** — all state from this project's files, not ~/.claude/
