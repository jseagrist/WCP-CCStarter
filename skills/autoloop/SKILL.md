---
name: autoloop
description: "Autonomous iteration loop — modify a file, evaluate against a metric, keep improvements, discard regressions. Runs indefinitely until stopped."
user-invocable: true
allowed-tools: Bash, Read, Write, Edit, Grep, Glob
effort: high
---

# /autoloop — Autonomous Iteration Loop

> Modify. Measure. Keep or discard. Repeat until stopped.
> Inspired by [karpathy/autoresearch](https://github.com/karpathy/autoresearch) — generalized beyond ML training to any measurable optimization target.

## Usage

```
/autoloop <objective> --metric <eval-command> --modify <file-or-glob> --budget <minutes>
```

**Examples:**
```
/autoloop "minimize bundle size" --metric "npm run build 2>&1 | grep 'First Load JS'" --modify "src/**/*.ts" --budget 3
/autoloop "maximize test coverage" --metric "pytest --cov --cov-report=term | grep TOTAL" --budget 5
/autoloop "reduce SQL query time" --metric "psql -c '\\timing' -c 'SELECT ...' | grep Time" --modify "queries/main.sql" --budget 2
/autoloop "lower Lighthouse score" --metric "npx lighthouse http://localhost:3000 --output=json | jq '.categories.performance.score'" --modify "src/components/**/*.tsx" --budget 5
/autoloop "optimize prompt accuracy" --metric "python eval.py | grep accuracy" --modify "prompts/system.md" --budget 1
```

## Parameters

| Parameter | Required | Default | Description |
|-----------|----------|---------|-------------|
| `<objective>` | yes | — | Plain-English description of what you're optimizing |
| `--metric <cmd>` | yes | — | Shell command that outputs the metric value. Must produce a parseable number. |
| `--modify <path>` | yes | — | File(s) the agent may edit. Glob patterns accepted. Files outside this scope are read-only. |
| `--budget <min>` | no | `5` | Max minutes per iteration (experiment timeout). Kill and discard if exceeded. |
| `--direction <dir>` | no | `lower` | `lower` = minimize metric, `higher` = maximize metric |
| `--branch <name>` | no | `autoloop/<date>` | Git branch for this run. Created automatically. |
| `--max-iters <N>` | no | `unlimited` | Stop after N iterations (default: run until interrupted) |
| `--min-improvement <N>` | no | `0` | Minimum metric delta to count as improvement (filters noise) |
| `--simplicity` | no | `on` | Reject improvements that add disproportionate complexity |
| `--dry-run` | no | `off` | Run one iteration and stop — useful to validate the metric command |

## Execution Protocol

### Phase 0: Setup (once)

1. **Validate the metric command.** Run it once, confirm it produces a parseable number.
   ```bash
   METRIC_OUTPUT=$(<metric-command> 2>&1)
   ```
   Extract the numeric value. If unparseable, stop and ask the user to fix the `--metric` command.

2. **Create the branch.**
   ```bash
   git checkout -b autoloop/<tag>
   ```
   The tag defaults to today's date (e.g., `autoloop/mar28`). If it exists, append `-2`, `-3`, etc.

3. **Initialize the results log.** Create `autoloop-results.tsv` (untracked) with header:
   ```
   iter	commit	metric	delta	status	seconds	description
   ```

4. **Establish baseline.** Run the metric command on the unmodified code. Record as iteration 0 with status `baseline`.

5. **Read the modifiable files.** Understand the current state before proposing changes.

6. **Confirm with the user.** Show:
   - Objective
   - Metric command and baseline value
   - Direction (minimize/maximize)
   - Modifiable files
   - Budget per iteration
   - Branch name

   Ask: "Begin autonomous loop?" On confirmation, enter the loop.

### Phase 1: The Loop

```
LOOP FOREVER (or until --max-iters):
```

**Step 1 — Plan the experiment.**
Review the current state: recent results, what's been tried, what worked, what didn't. Formulate a hypothesis and a specific change to test. Think in terms of:
- What is the current bottleneck?
- What hasn't been tried yet?
- Can I combine two near-misses?
- Can I simplify something that's working?

**Step 2 — Implement the change.**
Edit only files within the `--modify` scope. Make the smallest change that tests the hypothesis. Commit with a descriptive message:
```bash
git add <modified-files>
git commit -m "autoloop: <short description of what this tries>"
```

**Step 3 — Run the experiment.**
```bash
timeout <budget-seconds> bash -c '<metric-command>' > /tmp/autoloop-run.log 2>&1
```
- If the command times out → treat as failure, discard.
- If the command crashes → read the last 50 lines of the log, attempt one fix. If fix fails, discard and move on.

**Step 4 — Extract the metric.**
Parse the numeric value from the output. Compare to the current best.

**Step 5 — Keep or discard.**

**KEEP** if:
- Metric improved in the target direction (lower or higher, per `--direction`)
- Improvement exceeds `--min-improvement` threshold (if set)
- If `--simplicity` is on: the complexity cost is proportional to the gain. A 0.1% improvement that adds 50 lines of hacky code → discard. A 0.1% improvement from deleting code → keep. Use judgment.

**DISCARD** if:
- Metric is equal or worse
- Improvement is below `--min-improvement`
- Change adds disproportionate complexity (when `--simplicity` is on)

On discard:
```bash
git reset --hard HEAD~1
```

**Step 6 — Log the result.**
Append to `autoloop-results.tsv`:
```
<iter>	<commit>	<metric>	<delta>	<keep|discard|crash>	<seconds>	<description>
```

**Step 7 — Continue.**
Do NOT pause to ask the user if you should continue. Do NOT ask "should I keep going?" The user may be away. You are autonomous. If you run out of ideas:
- Re-read the modifiable files for new angles
- Review the results log for patterns (what direction of change tends to help?)
- Try combining previous near-misses
- Try more radical changes
- Try simplifying existing code

Return to Step 1.

### Phase 2: Completion

When the loop ends (manual interrupt, `--max-iters` reached, or `--dry-run`):

1. **Print a summary table** from `autoloop-results.tsv` — iterations run, improvements kept, best metric, improvement from baseline.
2. **Show the cumulative diff** from the branch point:
   ```bash
   git diff autoloop/<tag>~<N>..HEAD
   ```
3. **List the kept commits** with their descriptions and metric improvements.
4. **Leave the branch checked out.** The user decides whether to merge, cherry-pick, or discard.

## Results Log Format

`autoloop-results.tsv` (tab-separated, untracked by git):

```
iter	commit	metric	delta	status	seconds	description
0	a1b2c3d	0.9979	—	baseline	0	baseline measurement
1	b2c3d4e	0.9932	-0.0047	keep	287	increase learning rate to 0.04
2	c3d4e5f	1.0050	+0.0071	discard	301	switch to GeLU activation
3	d4e5f6g	0.0000	—	crash	12	double model width (OOM)
4	e5f6g7h	0.9918	-0.0014	keep	295	add rotary position embeddings
```

## Stall Detection

If 5 consecutive iterations are all discarded or crashed:
- **Pause and reassess.** Re-read all modifiable files. Review the full results log.
- **Try a different axis of optimization.** If you've been tweaking parameters, try architectural changes. If you've been adding features, try removing them.
- **Consider reverting to an earlier kept state** and exploring a different direction.
- After 10 consecutive failures, print a status update (in case the user is watching) summarizing what's been tried and what might be worth exploring manually.

## Complexity Budget (--simplicity mode)

When `--simplicity` is enabled (default), apply this heuristic:

| Metric improvement | Acceptable complexity cost |
|-------------------|---------------------------|
| > 5% | Major refactors OK |
| 1-5% | Moderate additions (< 30 lines net) |
| 0.1-1% | Minor changes only (< 10 lines net) |
| < 0.1% | Only keep if it simplifies (net negative lines) |

Removing code that maintains or improves the metric is always a keep. Simplification is a first-class objective.

## Safety

- **Branch isolation.** All work happens on a dedicated branch. Main/master is never touched.
- **Atomic commits.** Every experiment is one commit. Discards are clean `git reset --hard HEAD~1`.
- **Budget enforcement.** The `timeout` command hard-kills runaway experiments.
- **Scope restriction.** Only files matching `--modify` are edited. Everything else is read-only.
- **No package installation.** The agent works with existing dependencies only.
- **No destructive side effects.** The metric command should be read-only (measure, don't mutate). If it has side effects (e.g., writes to a database), the user is responsible for isolation.

## Tips

- **Start with `--dry-run`** to validate the metric command parses correctly before committing to a long run.
- **Use `--min-improvement`** to filter noise when the metric has natural variance (e.g., `--min-improvement 0.5` for percentage metrics).
- **Document discoveries** — if the autoloop discovers something interesting about the codebase, note it in your project docs or commit message.
- **Review the TSV** after a run — the pattern of what works and what doesn't is often more valuable than the final result.
- **Multiple runs on different axes** — run one loop optimizing for speed, another for quality, then manually merge the best of both.
