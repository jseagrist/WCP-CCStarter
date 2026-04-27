# /push — Stage, Commit & Push

Atomic push: stage all meaningful changes, generate a conventional commit message from the diff, commit, and push to the current remote branch. One command, zero friction.

## What to Do

### Step 1: Assess
- Run `git status --short` to see what's changed
- Run `git diff --stat` for staged + unstaged changes
- If there are NO changes (clean working tree), say "Nothing to push." and stop

### Step 2: Safety Checks
- **Never stage (case-insensitive matching):** `.env`, `*.key`, `credentials.*`, `seed-secrets.yaml`, `master.key`, `*.enc`, `*.pem`, `*.p12`, `*.pfx`
- **Skip NFS temp files:** `.nfs*`
- **Skip:** `settings.local.json`
- If sensitive files are in the diff, warn and exclude them

### Step 3: Stage
- Stage all modified and untracked files that pass safety checks
- Use specific file paths, not `git add -A`
- After staging, run `git status --short` to confirm

### Step 4: Generate Commit Message
- Analyze the staged diff to understand what changed
- Write a conventional commit message:
  - **Prefix:** `feat:`, `fix:`, `chore:`, `docs:`, `refactor:`, `test:` — pick the dominant one
  - **Subject line:** imperative mood, under 72 chars, captures the "why"
  - **Body (if >3 files or complex changes):** 2-4 bullet points summarizing key changes
- Keep it concise

### Step 5: Commit & Push
- Commit with the generated message (use HEREDOC for multi-line)
- Push to the current branch's remote tracking branch
- If no upstream is set, push with `-u origin <current-branch>`
- Report: commit hash, files changed, lines added/removed, remote URL

### Step 6: Confirm
- Run `git status` to verify clean working tree
- Report success: `Pushed <hash> to <remote>/<branch> — <N> files, +<added>/-<removed>`

## Principles
- Speed over ceremony — this is a "save my work" action
- Smart defaults — pick the right commit prefix from the diff, don't ask
- Safety rails — never push secrets or data files, always check before staging
- If push fails (auth, conflict, etc.), report the error clearly and stop — don't retry destructively
