---
name: firecrawl
description: "Web data extraction via Firecrawl v2 — scrape, crawl, map, search, AI extract, autonomous research agents, browser sandbox, change tracking. Use when the user says scrape, crawl, extract from a site, web search, monitor a page, track changes, or research a topic online."
user-invocable: true
allowed-tools: Bash, Read, Grep, Glob, Write
effort: low
---

# /firecrawl — Firecrawl Web Extraction

> Global skill. AI-native web scraping, crawling, search, structured extraction, autonomous research agents, cloud browser sandbox, and change tracking.

**Capability reference:** `~/.claude/skills/firecrawl/references/firecrawl_capabilities.md`

## API Key Resolution Order

The client resolves credentials in this order — never log or echo the value:

1. `FIRECRAWL_API_KEY` environment variable
2. `~/.config/firecrawl/api_key` file (chmod 600)

If none resolve, the client raises `RuntimeError` and prints how to set the key.

## Usage

```
/firecrawl <command> [args]
```

Dispatched to `~/.claude/skills/firecrawl/scripts/cli.py`:

```bash
python3 ~/.claude/skills/firecrawl/scripts/cli.py <command> [args]
```

## Commands

### `scrape <url> [--format markdown|html|json|screenshot|links|summary] [--wait MS] [--output FILE]`
Single-page scrape. Default format: `markdown`.

### `map <url> [--limit N] [--search QUERY]`
URL discovery from sitemap + cache. 1 credit flat.

### `crawl <url> [--limit N] [--depth N] [--include PATTERN] [--exclude PATTERN]`
Recursive site crawl. SDK auto-polls. Each page saved as JSON.

### `search <query> [--limit N] [--source web|news|images] [--category github|research|pdf] [--time h|d|w|m|y]`
Web search with optional full-content scrape. 2 credits / 10 results.

### `extract <url[,url2,...]> --prompt "description" [--schema field1,field2]`
LLM-powered structured data extraction. Supports `/*` wildcards for domain-wide.

### `agent <prompt> [--model spark-1-mini|spark-1-pro|spark-1-fast] [--max-credits N]`
Autonomous web research — no URLs needed. Defaults to `spark-1-mini` (60% cheaper). 5 free runs/day.

### `batch <file-with-urls> [--format markdown]`
Batch scrape URLs from a file (one per line).

### `track <url> [--mode git-diff|json] [--tag NAME]`
Snapshot a page and diff against the previous snapshot. `git-diff` is free; `json` adds 5 credits.

### `browser-create [--ttl SECONDS] [--profile NAME]`
Create a cloud Chromium session. Returns `session_id` + `cdp_url` + live view URLs. 2 credits/min.

### `browser-exec <session_id> --code "..." [--language python|javascript|bash]`
Execute code inside a browser session.

### `browser-list [--status active|closed]`
List browser sessions.

### `browser-delete <session_id>`
Close a browser session.

### `credits`
Print current credit balance and queue status.

## Output Location

Per-project: `./firecrawl_records/{domain}/{timestamp}_{label}.json` in the current working directory. Override with `FIRECRAWL_OUTPUT_DIR` env var.

## Module Usage (from other scripts)

```python
import sys
sys.path.insert(0, os.path.expanduser('~/.claude/skills/firecrawl/scripts'))
from firecrawl_client import FirecrawlClient

client = FirecrawlClient()
result = client.scrape_page("https://example.com", formats=["markdown"])
urls = client.map_site("https://example.com", limit=200)
pages = client.crawl_site("https://example.com", limit=100, max_depth=3)
data = client.extract_structured(["https://example.com"], prompt="Extract product name and price")
results = client.search("query", limit=10, sources=["news"], tbs="qdr:w")
research = client.agent("Find founders + latest funding for Acme Corp", model="spark-1-mini")
diff = client.scrape_with_change_tracking("https://example.com/pricing", mode="git-diff", tag="daily")
client.save_results(result, domain="example.com", label="scrape")
```

## Security Rules

1. **NEVER** log, print, or echo the API key
2. **NEVER** store keys in skill files, scripts, or git-tracked locations
3. Use env var or `~/.config/firecrawl/api_key` only
4. The client raises `RuntimeError` (no key value in message) if no key resolves

## Prerequisites

```bash
pip install firecrawl-py
```

Or use a project venv that has `firecrawl-py` installed.

## Error Handling

- **401 Unauthorized**: API key missing or invalid — check resolution order above
- **429 Rate Limited**: Reduce concurrency, add `--wait`, or split batches
- **Timeout / empty content**: Increase `--wait`, try `--format html`, or use `actions` for SPAs
- **PDF extraction issues**: Pass `parsers={"pdf": "ocr"}` for forced OCR

## Pricing Quick Reference

| Operation | Cost |
|-----------|------|
| Scrape | 1 credit/page (+4 JSON, +4 enhanced proxy) |
| Crawl | 1 credit/page |
| Map | 1 credit flat |
| Search | 2 credits / 10 results |
| Extract | Dynamic (15 tokens = 1 credit) |
| Agent | Dynamic — use `--max-credits` cap |
| Browser | 2 credits/minute |
| Change Tracking (json) | +5 credits/page |
