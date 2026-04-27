# /checkpoint — Save Session State

Capture the current session state into repo-local files. All state lives in THIS repo, not in ~/.claude/.

## What to Do

### Step 1: Update `.claude/STATUS.md`
- Current phase, status, last updated date
- Recent actions (what was done this session)
- Next steps (prioritized)
- Blockers (if any)

### Step 2: Update `.claude/WORKSTREAMS.md`
- Update `state` and `next` fields for active workstreams that progressed
- Mark completed items with `status: completed` and date
- Add new workstreams discovered during this session
- Update priorities if changed

### Step 3: Update Active Workstream PLAYBOOK.md (if applicable)
If any work was done on a specific workstream, update its PLAYBOOK.md:
- **Current State** — reflect what changed
- **Key Decisions** — add any architecture or design decisions made this session
- **Key Files** — add new files created, update descriptions for modified files
- **Key Findings** — add discoveries, gotchas, or mappings learned

If the work spans multiple workstreams, update ALL relevant playbooks.

### Step 4: Commit
- Stage all updated state files
- Commit: `chore: checkpoint — <brief summary of session state>`
- Push to remote

### Step 5: Report
- Summarize what was captured
- List which files were updated
- Confirm push success

## When to Use
- Before ending a significant session
- Before shifting to a completely different workstream
- When you sense context compression is approaching
- When the user says "wrap up" or "save state"
- Proactively during long sessions at natural breakpoints

## Principles
- Repo-local state only — nothing written to ~/.claude/
- Brief and fresh beats comprehensive — capture what matters, not everything
- STATUS.md is the "30-second orientation"
- WORKSTREAMS.md is the "priority tracker"
- **PLAYBOOKs are workstream memory** — every technical decision, file path, gotcha, and discovery goes here
