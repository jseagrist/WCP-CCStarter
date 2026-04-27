---
name: yt-search
description: "Search YouTube and return structured video results with metadata (views, subscribers, duration, dates, view/sub ratio)"
user-invocable: true
allowed-tools: Bash
effort: low
---

# /yt-search — YouTube Search

> Structured YouTube search via yt-dlp. Returns ranked results with channel metadata and engagement ratios.

## Prerequisites

- `yt-dlp` installed (`pip install yt-dlp`)

## Usage

```
/yt-search <query> [--count N] [--months N] [--no-date-filter]
```

## Execution

Run the search script:

```bash
python3 ~/.claude/skills/yt-search/scripts/search.py "<query>" --count <N> --months <M>
```

**Defaults:** 20 results, last 6 months.

## Output

Each result includes: title, channel (with subscriber count), view count, duration, upload date, URL, and views/subscribers ratio (engagement signal).
