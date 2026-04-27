# CCStarter — Claude Code Starter Kit

A production-tested configuration for [Claude Code](https://docs.anthropic.com/en/docs/claude-code) that ships global directives, security hooks, session lifecycle commands, and a curated set of skills. Built from hundreds of hours of real-world Claude Code usage.

## What's Included

| Category | Contents |
|----------|----------|
| **Global Directives** | `CLAUDE.md` — behavioral contract, security rules, delegation model, verification standards |
| **Security Hooks** | 7 shell scripts — universal guardrail + 6 targeted security hooks |
| **Slash Commands** | 3 session lifecycle commands (`/session-start`, `/checkpoint`, `/push`) |
| **Skills** | 6 rich skills with bundled scripts and references |

## Quick Start

### Option A: Shell install

```bash
git clone https://github.com/K4LUTN/CCStarter.git
cd CCStarter
./install.sh
```

The installer:
1. Backs up your existing `~/.claude/CLAUDE.md` (if any)
2. Copies all files to `~/.claude/`
3. Sets hook scripts as executable
4. Merges hook configuration into `~/.claude/settings.json` (or creates it)

### Option B: Let Claude Code do it

Open Claude Code and paste this:

> Clone https://github.com/K4LUTN/CCStarter.git to a temp directory, then install it: copy CLAUDE.md to ~/.claude/CLAUDE.md (back up existing first), copy all hooks/*.sh to ~/.claude/hooks/ (chmod +x), copy all commands/*.md to ~/.claude/commands/, copy all skills/ subdirectories to ~/.claude/skills/, and merge the hooks JSON config from install.sh into ~/.claude/settings.json (create it if it doesn't exist, merge into the existing "hooks" key if it does). After install, remove the temp clone.

Claude will read the repo, understand the structure, and set everything up — including the settings.json merge. This is the easiest path if you're already in a Claude Code session.

### After install

Customize the **System** section at the bottom of `~/.claude/CLAUDE.md` with your host and user info.

### Prerequisites

- [Claude Code](https://docs.anthropic.com/en/docs/claude-code) installed
- `jq` (used by hooks — `sudo apt install jq` / `brew install jq`)
- `bash` 4+ (macOS ships bash 3 — `brew install bash` if needed)

---

## Global Directives (`CLAUDE.md`)

The `CLAUDE.md` file is your behavioral contract with Claude. It's loaded automatically at the start of every session and shapes how Claude works with you. Key sections:

- **Identity & Communication** — Elevated tone, analysis-first, no filler
- **Workflow** — Explore → Plan → Implement → Commit (skip for trivial tasks)
- **Hard Rules** — No sudo, no config self-modification, conventional commits, destructive op confirmation
- **Security** — Zero-tolerance credential handling, redaction-first file reading, transcript awareness
- **Verification** — Code verification (type check, lint, test), claim verification (mechanical over LLM self-review), hallucination guards
- **Checkpoint Discipline** — Flush state at 40% and 80% context, proactively at breakpoints
- **Repo-Local State** — All project state in `.claude/STATUS.md` + `.claude/WORKSTREAMS.md`, never in `~/.claude/`
- **Agent Delegation** — Opus orchestrates, Sonnet and Haiku execute. Never inverted. Never consolidated.

---

## Security Hooks

Hooks are shell scripts that fire on Claude Code events. They read JSON from stdin and exit `0` (allow) or `2` (block with message on stderr). All hooks are wired via `~/.claude/settings.json`.

### `guardrail.sh` (PreToolUse — Bash)

**What it does:** Universal safety guardrail that blocks destructive system commands before they execute. Covers 13 rule categories:

| Rule | Blocks | Why |
|------|--------|-----|
| **1. No sudo** | `sudo <anything>` | Claude should never escalate privileges. Tell the user to run it themselves. |
| **2. No force-push** | `git push --force`, `git push -f` | Destroys remote history. Pull and resolve conflicts instead. |
| **3. No disk destruction** | `mkfs`, `wipefs`, `fdisk`, `parted` | Filesystem formatting is irreversible. User-only operation. |
| **4. No disk overwrites** | `dd of=/dev/*`, `> /dev/sda` | Direct block device writes destroy data. User-only operation. |
| **5. No system control** | `shutdown`, `reboot`, `halt`, `poweroff`, `init 0/6` | An AI agent should never shut down the system. |
| **6. No catastrophic kills** | `kill -9 1`, `kill -9 -1`, `killall -9` | Killing init or all processes crashes the system. |
| **7. No chmod 777** | `chmod 777 <path>` | World-writable permissions are always a security hole. Use specific permissions. |
| **8. No fork bombs** | `:(){ :\|:& };:` patterns | Exhausts the process table and crashes the system. |
| **9. No firewall flush** | `iptables -F`, `nft flush ruleset` | Flushing all rules can lock you out of SSH on remote servers. |
| **10. No rm -rf root/home** | `rm -rf /`, `rm -rf ~`, `rm -rf /*` | Catastrophic deletion. User-only if truly intended. |
| **11. No reading secrets raw** | `cat .env`, `cat credentials`, `head *.pem` | Transcripts are permanent. Pipe through `sed 's/=.*/=***/'` instead. |
| **12. No echoing secrets** | `echo $API_KEY`, `printf $TOKEN` | Same — never print credentials to stdout. Assign to a variable and use directly. |
| **13. No destructive git ops** | `git reset --hard`, `git clean -fd` | Discards uncommitted work. Be specific about what to restore. |

Additionally, **package installs** (`pip install`, `npm install <pkg>`, `brew install`, etc.) trigger a confirmation prompt — not a hard block, but a gate that asks the user to confirm. Lockfile installs (`npm ci`, `npm install` with no args, `pip install -e .`) are exempt.

**Why it matters:** These commands are either irreversible, affect the entire system, or leak secrets into permanent transcripts. None of them have a legitimate use case from within an AI coding agent — they should always be run by the user directly.

**When it fires:** Every Bash command, before execution. Deterministic pattern matching, zero LLM cost.

### `enforce-config-protection.sh` (PreToolUse)

**What it does:** Hard-denies any Edit or Write to `CLAUDE.md`, `settings.json`, `settings.local.json`, or its own script file. Also catches project-level `CLAUDE.md` files by detecting the file name in a git repo context.

**Why it matters:** Claude should never autonomously modify its own instructions or permissions. This is the most important security boundary — without it, a sufficiently persuasive prompt or tool output could cause Claude to weaken its own rules.

**When it fires:** Every Edit/Write/NotebookEdit call, before the action executes. If the target is a protected file, the action is denied before the user even sees a permission prompt.

### `enforce-config-protection-ask.sh` (PermissionRequest)

**What it does:** Belt-and-suspenders companion to the above. Intercepts the permission dialog for protected files and auto-denies them.

**Why it matters:** Catches edge cases where the PreToolUse hook might not fire (e.g., permission caching).

### `block-sensitive-content.sh` (PreToolUse)

**What it does:** Blocks any Write/Edit/NotebookEdit whose content matches a regex pattern from `~/.claude/sensitive-topics.txt`. 

**Why it matters:** Prevents Claude from writing sensitive content (names, legal matters, confidential topics) to files, plans, or transcripts — even if instructed to do so.

**When it fires:** Every write operation. Gracefully no-ops if `sensitive-topics.txt` doesn't exist.

**Setup:** Create `~/.claude/sensitive-topics.txt` with one regex pattern per line:
```
# Example sensitive-topics.txt
social.security|ssn|\b\d{3}-\d{2}-\d{4}\b
employee.*termination
salary|compensation.*\$
medical.*diagnosis
```

### `block-secret-output.sh` (PostToolUse)

**What it does:** Scans Bash command output for credential-shaped values (password, token, api_key patterns). Blocks short outputs that look like leaked secrets. Also catches commands that explicitly fetch secrets and print them to stdout.

**Why it matters:** Transcripts are permanent. Any credential printed to the terminal exists in session history forever. This hook catches accidental leaks before they land in the conversation.

**When it fires:** After every Bash command completes. Only inspects short outputs (5 lines or fewer) to avoid false positives on legitimate command output.

### `warn-sensitive-prompt.sh` (UserPromptSubmit)

**What it does:** Emits a warning (does NOT block) when your prompt matches any pattern from `sensitive-topics.txt`. The warning is surfaced to Claude as context, so it knows to give an ephemeral response only — no writing to files, no committing, no persistence.

**Why it matters:** You might not realize you're about to discuss something sensitive. The warning gives Claude the context to handle it appropriately without you having to remember to add caveats.

**When it fires:** Every time you submit a prompt. Gracefully no-ops if `sensitive-topics.txt` doesn't exist.

### `sensitive-session-scrub.sh` (Stop)

**What it does:** When a Claude Code session ends, scans `~/.claude/projects`, `plans`, `paste-cache`, `tasks`, and `history.jsonl` for matches against your sensitive topic patterns. Appends findings to `~/.claude/sensitive-audit.log` and prints to stderr.

**Why it matters:** Even with the write-blocking and prompt-warning hooks, sensitive content can leak into Claude Code's internal state files (plans, task descriptions, conversation history). This hook surfaces those leaks so you can clean them up.

**When it fires:** Session end. Does NOT auto-delete — reports findings and lets you decide.

---

## Slash Commands

Slash commands are markdown files in `~/.claude/commands/` that Claude reads when you type `/<name>`. They define workflows that Claude follows step by step.

### `/session-start` — Verified Session Start

**When to use:** At the beginning of every session. Type `/session-start` and Claude will orient itself from your repo's state files.

**What it does:**
1. Reads `.claude/STATUS.md` and `.claude/WORKSTREAMS.md` from the current repo
2. Verifies each workstream's stated status is still accurate (checks git log, file state)
3. Flags anything that changed since last session
4. Presents a structured brief: changes detected, active priorities, blockers, completed items
5. Updates any stale state
6. Asks "What's on the agenda today?"

**Why it exists:** Without this, every session starts cold. Claude doesn't know what you were working on, what's blocked, or what changed overnight. `/session-start` gives you a 30-second orientation instead of 5 minutes of "let me read the codebase."

**Prerequisite:** Your repo needs `.claude/STATUS.md` and `.claude/WORKSTREAMS.md`. If they don't exist, Claude will create them on first `/checkpoint`.

### `/checkpoint` — Save Session State

**When to use:**
- Before ending a significant work session
- Before switching to a completely different task
- When you sense context is getting long (Claude's context window is filling up)
- Proactively at natural breakpoints during long sessions

**What it does:**
1. Updates `.claude/STATUS.md` with current state, recent actions, next steps, blockers
2. Updates `.claude/WORKSTREAMS.md` with progress on active workstreams
3. Updates any relevant `PLAYBOOK.md` files with technical decisions, key findings, gotchas
4. Commits all state files with `chore: checkpoint — <summary>`
5. Pushes to remote

**Why it exists:** Claude Code sessions can run for hours. When context compresses (the conversation gets too long and Claude summarizes older messages), you lose working state. `/checkpoint` flushes everything to disk so compression is a non-event — the state survives in files, not in conversation history.

**The Playbook Pattern:** Every active workstream should have a `docs/<workstream>/PLAYBOOK.md`. Playbooks are workstream memory — they capture technical decisions, file paths, data gotchas, bug fixes with root cause, and architectural choices. If Claude learned something during the session that someone (including future Claude sessions) would need later, it goes in the playbook.

### `/push` — Stage, Commit & Push

**When to use:** Whenever you want to save your work to git. Type `/push` instead of manually staging, writing commit messages, and pushing.

**What it does:**
1. Runs `git status` and `git diff` to assess changes
2. Safety-checks for secrets (`.env`, `*.key`, `credentials.*`, `*.pem`, etc.) — warns and excludes
3. Stages all safe files using specific paths (never `git add -A`)
4. Analyzes the diff and generates a conventional commit message (`feat:`, `fix:`, `chore:`, etc.)
5. Commits and pushes to the current branch
6. Reports: commit hash, files changed, lines added/removed

**Why it exists:** Eliminates the friction of writing good commit messages and the risk of accidentally committing secrets. One command, zero ceremony, consistent quality.

---

## Skills

Skills are richer than slash commands — they include bundled scripts, reference files, and sometimes full Python toolkits. They live in `~/.claude/skills/<name>/` and are invoked the same way: `/<name>`.

### `/pdf` — Markdown to PDF Converter

**What it does:** Converts any markdown file to a beautifully formatted PDF with Typora-inspired clean-light styling. Uses Segoe UI fonts (falls back to system fonts), proper heading hierarchy, styled code blocks, tables, blockquotes, and horizontal rules.

**When to use:** Whenever you need to turn a markdown document into a shareable PDF — reports, memos, briefs, documentation.

**How to use:**
```
/pdf path/to/document.md
/pdf path/to/document.md output.pdf
```

**Key feature:** Zero external dependencies. Pure Python stdlib — no LaTeX, no wkhtmltopdf, no Chrome/Puppeteer. The `md2pdf.py` script handles TrueType font subsetting, PDF object construction, and markdown parsing entirely in stdlib. Works on any system with Python 3.8+.

**Technical details:** The converter handles:
- Full markdown syntax (headings, bold, italic, code, links, lists, tables, blockquotes, horizontal rules)
- Unicode and special characters via TrueType font subsetting
- Automatic page breaks with orphan/widow protection
- Configurable page size and margins
- Code blocks with monospace font and light gray background

### `/excalidraw-diagram` — Visual Diagram Creator

**What it does:** Generates Excalidraw `.excalidraw` JSON files from natural language descriptions. Produces diagrams that **argue visually** — not just labeled boxes, but shapes that mirror the behavior of what they represent.

**When to use:** Architecture diagrams, workflow visualizations, system designs, process flows, concept explanations — anything where a visual argument is more powerful than text.

**How to use:**
```
/excalidraw-diagram "Show the CI/CD pipeline from PR to production"
/excalidraw-diagram "Architecture of the auth system with OAuth flow"
```

**Key features:**
- **Design methodology built in:** The skill follows a structured process — assess depth, map concepts to visual patterns, ensure variety, sketch flow, then generate JSON
- **Visual pattern library:** Fan-out, convergence, tree, spiral/cycle, cloud, assembly line, side-by-side, gap/break — each with clear guidance on when to use
- **Evidence artifacts:** For technical diagrams, includes actual code snippets, JSON examples, real event names — not just generic labels
- **Render-validate loop:** After generating JSON, renders to PNG via Playwright, views the result, and iterates until the diagram looks right
- **Customizable color palette:** All colors defined in `references/color-palette.md` — edit one file to match your brand
- **Section-by-section construction:** Large diagrams are built one section at a time to avoid output token limits and improve quality

**Setup (for PNG rendering):**
```bash
cd ~/.claude/skills/excalidraw-diagram/references
uv sync
uv run playwright install chromium
```

Without this setup, the skill still generates valid `.excalidraw` JSON files that can be opened in [excalidraw.com](https://excalidraw.com) or any Excalidraw-compatible editor.

### `/autoloop` — Autonomous Iteration Loop

**What it does:** Modifies a file, evaluates against a metric, keeps improvements, discards regressions. Repeats autonomously until stopped. Inspired by [karpathy/autoresearch](https://github.com/karpathy/autoresearch), generalized beyond ML training.

**When to use:** Any measurable optimization target:
- Minimize bundle size
- Maximize test coverage
- Reduce SQL query time
- Lower Lighthouse performance score
- Optimize prompt accuracy
- Shrink Docker image size

**How to use:**
```
/autoloop "minimize bundle size" --metric "npm run build 2>&1 | grep 'First Load JS'" --modify "src/**/*.ts" --budget 3
/autoloop "maximize test coverage" --metric "pytest --cov --cov-report=term | grep TOTAL" --budget 5
/autoloop "reduce SQL query time" --metric "psql -c '\\timing' -c 'SELECT ...' | grep Time" --modify "queries/main.sql"
```

**Key features:**
- **Branch isolation:** All work happens on a dedicated `autoloop/<tag>` branch. Main is never touched.
- **Atomic experiments:** Every change is one commit. Discards are clean `git reset --hard HEAD~1`.
- **Budget enforcement:** `timeout` hard-kills runaway experiments.
- **Simplicity budget:** By default, rejects improvements that add disproportionate complexity. A 0.1% gain from deleting code is a keep; a 0.1% gain from adding 50 lines of hacks is a discard.
- **Stall detection:** After 5 consecutive failures, reassesses strategy. After 10, prints a status update.
- **Results log:** `autoloop-results.tsv` tracks every iteration with commit hash, metric value, delta, status, duration, and description.
- **Fully autonomous:** Does NOT pause to ask "should I continue?" — designed to run unattended.

**Parameters:**
| Parameter | Default | Description |
|-----------|---------|-------------|
| `--metric <cmd>` | required | Shell command that outputs a parseable number |
| `--modify <path>` | required | File(s) the agent may edit (glob patterns OK) |
| `--budget <min>` | `5` | Max minutes per iteration |
| `--direction` | `lower` | `lower` = minimize, `higher` = maximize |
| `--max-iters <N>` | unlimited | Stop after N iterations |
| `--min-improvement <N>` | `0` | Minimum delta to count as improvement |
| `--simplicity` | `on` | Reject disproportionately complex improvements |
| `--dry-run` | `off` | Run one iteration only (validate metric command) |

### `/firecrawl` — Web Data Extraction

**What it does:** AI-native web scraping, crawling, search, structured extraction, autonomous research agents, cloud browser sandbox, and change tracking. Powered by the [Firecrawl](https://firecrawl.dev) API.

**When to use:** Scrape a webpage, crawl a site, search the web, extract structured data, monitor page changes, or run autonomous web research.

**How to use:**
```
/firecrawl scrape https://example.com
/firecrawl search "latest funding rounds AI startups" --limit 20
/firecrawl crawl https://docs.example.com --limit 50 --depth 3
/firecrawl extract https://example.com/pricing --prompt "Extract plan names and prices"
/firecrawl agent "Find the founders and latest funding for Acme Corp"
/firecrawl track https://example.com/pricing --mode git-diff
```

**Prerequisites:**
```bash
pip install firecrawl-py
```

**API key setup** (pick one):
1. Set `FIRECRAWL_API_KEY` environment variable
2. Create `~/.config/firecrawl/api_key` (chmod 600) with your key

**Commands:**
| Command | Description | Cost |
|---------|-------------|------|
| `scrape <url>` | Single page (markdown, html, json, screenshot, links) | 1 credit/page |
| `map <url>` | URL discovery from sitemap + cache | 1 credit flat |
| `crawl <url>` | Recursive site crawl | 1 credit/page |
| `search <query>` | Web search with optional full-page scrape | 2 credits/10 results |
| `extract <url> --prompt "..."` | LLM-powered structured extraction | Dynamic (15 tokens = 1 credit) |
| `agent <prompt>` | Autonomous web research (no URLs needed) | Dynamic — use `--max-credits` cap |
| `batch <file>` | Batch scrape URLs from a file | 1 credit/page |
| `track <url>` | Snapshot and diff against previous | Free (git-diff) or +5 (json) |
| `browser-*` | Cloud Chromium sessions | 2 credits/min |
| `credits` | Check balance | Free |

### `/yt-search` — YouTube Search

**What it does:** Searches YouTube and returns structured results with metadata: title, channel, subscriber count, view count, duration, upload date, URL, and views/subscribers ratio (engagement signal).

**When to use:** Research what content exists on YouTube for a topic, find popular videos, compare channel engagement, discover educational resources.

**How to use:**
```
/yt-search "Claude Code tutorial"
/yt-search "rust async programming" --count 30 --months 3
/yt-search "machine learning 2026" --no-date-filter
```

**Prerequisites:**
```bash
pip install yt-dlp
```

**Parameters:**
| Parameter | Default | Description |
|-----------|---------|-------------|
| `--count N` | 20 | Number of results |
| `--months N` | 6 | Only show videos from the last N months |
| `--no-date-filter` | off | Show all results regardless of date |

### `/notebooklm` — Google NotebookLM Automation

**What it does:** Full programmatic access to Google NotebookLM — including capabilities not exposed in the web UI. Create notebooks, add sources (URLs, YouTube, PDFs, audio, video, images), chat with content, generate all artifact types (podcasts, study guides, FAQs, timelines, briefing docs, quizzes, flashcards, infographics, slide decks), and download results in multiple formats.

**When to use:**
- "Create a podcast about this topic"
- "Generate a study guide from these documents"
- "Make a briefing doc from these URLs"
- "Turn this research into a FAQ"
- "Create flashcards from this paper"

**How to use:**
```
/notebooklm create "Project Research" --sources https://example.com/paper.pdf
/notebooklm generate podcast
/notebooklm generate study-guide
/notebooklm chat "What are the key findings?"
/notebooklm download podcast --format mp3
```

**Prerequisites:**
```bash
pip install notebooklm-py
notebooklm login     # opens browser for Google OAuth
```

**Key features:**
- Creates notebooks and adds sources programmatically
- Generates 10+ artifact types (podcast, study guide, FAQ, timeline, briefing doc, quiz, flashcards, infographic, slide deck, mind map)
- Downloads artifacts in multiple formats (mp3, wav, markdown, pdf, png, pptx)
- Chats with notebook content
- Supports parallel workflows via `NOTEBOOKLM_HOME` env var

**For headless servers** (no display): Run `notebooklm login` on a machine with a browser, then copy `~/.notebooklm/storage_state.json` to the server.

---

## Repo-Local State Pattern

The CLAUDE.md and slash commands work together to implement a **repo-local state pattern** that solves the biggest pain point in long Claude Code sessions: context loss.

### The Problem

Claude Code sessions can run for hours. As the conversation grows, older messages get compressed (summarized) to fit the context window. When that happens, Claude loses working knowledge — what files it changed, what bugs it found, what decisions were made.

### The Solution

Two files in every repo, tracked by git:

**`.claude/STATUS.md`** — 30-second orientation. Current phase, recent actions, next steps, blockers. Updated every `/checkpoint`.

**`.claude/WORKSTREAMS.md`** — Priority tracker. Each active workstream with status, description, completed items, and next steps. Updated every `/checkpoint`.

**`docs/<workstream>/PLAYBOOK.md`** — Workstream memory. Technical decisions, key file paths, data gotchas, bug root causes. One per active workstream.

### The Lifecycle

```
/session-start          → reads state, verifies, presents brief
  ... work ...
/checkpoint             → flushes state to disk, commits
  ... more work ...
/checkpoint             → flushes again (do this at natural breakpoints)
  ... done ...
/push                   → commits final changes
```

Context compression becomes a non-event. The state files survive because they're on disk, not in conversation history.

---

## Customization

### Sensitive Topics

Create `~/.claude/sensitive-topics.txt` to activate the sensitive-content hooks:

```
# One regex pattern per line. Lines starting with # are comments.
# These patterns are matched case-insensitively against:
#   - File content being written (block-sensitive-content.sh)
#   - Your prompts (warn-sensitive-prompt.sh)
#   - Session state files on exit (sensitive-session-scrub.sh)

social.security|ssn|\b\d{3}-\d{2}-\d{4}\b
employee.*termination|fired|laid.off
salary|compensation.*\$\d
medical.*diagnosis|hipaa
```

### System Section

Edit the **System** section at the bottom of `~/.claude/CLAUDE.md` to match your environment:

```markdown
## System

- Host: my-workstation (192.168.1.100). User: jsmith.
- I SSH in from my MacBook. All work on the server.
- Integrations: Slack bot @claude-dev. Same rules apply.
```

### Adding Your Own Skills

Create a new directory under `~/.claude/skills/<name>/` with a `SKILL.md` file. The SKILL.md frontmatter defines how Claude discovers and invokes the skill:

```yaml
---
name: my-skill
description: "What this skill does — used for auto-detection"
user-invocable: true
allowed-tools: Bash, Read, Write, Edit
---
```

### Adding Your Own Commands

Create a markdown file in `~/.claude/commands/<name>.md`. The file name becomes the slash command (`/name`). The content is instructions that Claude follows step by step.

---

## File Structure

```
CCStarter/
├── README.md                              # This file
├── install.sh                             # One-command installer
├── CLAUDE.md                              # Global directives (→ ~/.claude/CLAUDE.md)
├── hooks/
│   ├── guardrail.sh                       # Universal safety guardrail (13 rules)
│   ├── enforce-config-protection.sh       # Block self-modification of config
│   ├── enforce-config-protection-ask.sh   # Belt-and-suspenders for permission dialogs
│   ├── block-sensitive-content.sh         # Block writes matching sensitive patterns
│   ├── block-secret-output.sh             # Block credential leaks in Bash output
│   ├── warn-sensitive-prompt.sh           # Warn on sensitive prompt content
│   └── sensitive-session-scrub.sh         # Audit session state on exit
├── commands/
│   ├── session-start.md                   # /session-start
│   ├── checkpoint.md                      # /checkpoint
│   └── push.md                            # /push
└── skills/
    ├── pdf/                               # /pdf — Markdown to PDF (zero deps)
    │   ├── SKILL.md
    │   ├── reference.md
    │   └── md2pdf.py
    ├── excalidraw-diagram/                # /excalidraw-diagram — Visual diagrams
    │   ├── SKILL.md
    │   └── references/
    ├── autoloop/                           # /autoloop — Autonomous optimization
    │   └── SKILL.md
    ├── firecrawl/                          # /firecrawl — Web extraction
    │   ├── SKILL.md
    │   ├── references/
    │   └── scripts/
    ├── yt-search/                          # /yt-search — YouTube search
    │   ├── SKILL.md
    │   └── scripts/
    └── notebooklm/                        # /notebooklm — Google NotebookLM
        ├── SKILL.md
        └── PROMPT_FRAMEWORK.md
```

## Acknowledgments

- `/autoloop` is adapted from Andrej Karpathy's [autoresearch](https://github.com/karpathy/autoresearch) — generalized beyond ML training to any measurable optimization target
- `/yt-search` is built on [yt-dlp](https://github.com/yt-dlp/yt-dlp)
- `/firecrawl` wraps the [Firecrawl](https://firecrawl.dev) API via [firecrawl-py](https://github.com/mendableai/firecrawl)
- `/notebooklm` uses [notebooklm-py](https://github.com/teng-lin/notebooklm-py)
- `/excalidraw-diagram` generates JSON for [Excalidraw](https://excalidraw.com)

## License

MIT
