---
name: pdf
description: Convert markdown files to beautifully formatted PDFs with Typora clean-light styling. Zero dependencies — pure Python stdlib with Segoe UI fonts.
allowed-tools: Bash(python3*) Read(*) Glob(*)
argument-hint: <input.md> [output.pdf]
---

# Markdown to PDF

Run `md2pdf.py` bundled alongside this skill. For full details see [reference.md](reference.md).

```bash
python3 "${CLAUDE_SKILL_DIR}/md2pdf.py" <input.md> [output.pdf]
```

If output omitted, writes `<input>.pdf` in the same directory. After running, tell the user the path and size. To open on Windows/WSL: `explorer.exe "$(wslpath -w '<path>')"`.
