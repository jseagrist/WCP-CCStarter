# NotebookLM Prompt Framework — Simplicity Rules

**MANDATORY: Read before crafting ANY generation prompt.**

## The Core Problem

NotebookLM's generation engine (infographics, videos, slide decks) is NOT a precision layout tool. It interprets prompts loosely and renders what it can. Overloading it with detail produces cluttered, unreadable output. Treat NotebookLM like a 12-year-old — simple language, few boxes, clear flow.

## Rule Zero: Source File Controls Output (MOST IMPORTANT)

**NotebookLM renders from the SOURCE, not just the prompt.** If you feed it a 500-line technical document, it will try to represent all of it — no matter how simple your prompt is. The prompt guides style and layout; the source controls content density.

**MANDATORY process for visual artifacts:**
1. **Create a dedicated graphic source file** — a short, simplified markdown (under 30 lines) with ONLY the content you want in the graphic
2. **Delete any other sources** from the notebook to avoid taint
3. **Add ONLY the graphic source file** as the notebook's sole source
4. **Wait for processing**, then generate

**Naming convention:** `[OriginalName]Graphic.md` — e.g., `DeploymentPipelineGraphic.md` alongside `DeploymentPipeline.md`

**The graphic source file should contain:**
- A title
- 6-7 steps/sections max
- One sentence per step
- Zero technical jargon, field names, or data references
- Plain business language only

**NEVER feed the full reference document as a source for visual generation.** The full doc is for podcasts, reports, and chat — not infographics or videos.

## Rules for Visual Artifacts (Infographics, Videos, Slide Decks)

### 1. Max 6-7 High-Level Steps/Boxes
- Identify the 3-4 major phases of the process
- Each phase gets 1-2 boxes max
- Total boxes in the main graphic: **never more than 7**

### 2. No Field Names, Status Codes, or Technical Detail
- No database columns, API fields, or code references
- No timing data, percentages, or metrics in the prompt
- Use plain business language: "Call comes in" not "call_received_at timestamp captured"

### 3. One Sentence Per Box
- Each box/step gets ONE short description
- Example: "Warehouse picks items from shelves" — not a paragraph

### 4. Detail Goes in Separate Graphics
- If the user wants field-level detail, generate **separate per-stage infographics**
- Main graphic = executive overview (the "30,000 foot view")
- Stage graphics = zoom into one phase with more detail (still max 6-7 items)

### 5. Always Include Spelling QC

Every visual artifact prompt MUST end with: "Double-check the spelling of every word before finalizing." NotebookLM frequently produces typos and misspellings in generated graphics.

**Limitation:** This instruction reduces but does not eliminate typos. NotebookLM renders images, not editable text — it cannot truly proofread. For client-facing or presentation-quality graphics, always do a manual spelling review after download (Canva, Figma, or similar). Flag this to the user when delivering graphics.

### 6. Prompt Template for Visual Artifacts

```
Create a [landscape/portrait] [infographic/video/slide deck] showing [PROCESS NAME].

Show [N] simple steps in a left-to-right flow:
1. [Step name] — [one sentence]
2. [Step name] — [one sentence]
...

Use [style] style. Keep it clean and simple — no technical jargon.
Double-check the spelling of every word before finalizing.
```

### 7. Anti-Patterns (NEVER DO THESE)

- Dumping the entire source document structure into the prompt
- Including SQL, column names, or data schemas
- Listing 12+ steps when 6 would capture the same flow
- Adding timing ranges, percentages, or validation results
- Writing multi-paragraph descriptions for each step
- Treating the prompt like a specification document

## Examples

### BAD Prompt (too complex)
> "Create a landscape infographic showing the 12-step order fulfillment lifecycle: Step 1 Order Placed (order_created_at, order_type IN 'standard','express','overnight', priority_level 1-4, warehouse_assignment via zone_id...) Step 2 Picking (pick_started_at timestamp, picker assignment via employee_id/shift_id, bin location via SKU_LOC_MAP...) [continues for 500 more words with every field and timing range]"

### GOOD Prompt (right level)
> "Create a landscape infographic showing Order Fulfillment in 6 steps flowing left to right: 1. Order Placed — customer submits order 2. Warehouse Picks — items pulled from shelves 3. Quality Check — order verified for accuracy 4. Packing — items boxed and labeled 5. Shipping — carrier picks up package 6. Delivery — customer receives order. Keep it clean and simple."

## Multi-Graphic Strategy

For complex processes, use a **hub-and-spoke** approach:
1. **Hub graphic:** 6-7 box overview of the full process
2. **Spoke graphics:** One per phase, zooming in with more detail (still keeping each spoke to 6-7 items max)

This gives the user both the executive summary AND the detail, without cramming everything into one unreadable image.

## Environment Setup

### Desktop/Laptop (with display server)
```bash
pip install notebooklm-py
notebooklm login    # opens browser for Google OAuth
notebooklm list     # verify auth works
```

### Headless Server (no display)
Auth must be generated on a machine with a browser, then transferred:
```bash
# On machine with browser:
notebooklm login
# Transfer to server:
scp ~/.notebooklm/storage_state.json user@server:~/.notebooklm/storage_state.json
```

### Deleting Sources (interactive prompt workaround)
The CLI prompts for confirmation. Pipe `echo "y"`:
```bash
echo "y" | notebooklm source delete <source_id>
```
