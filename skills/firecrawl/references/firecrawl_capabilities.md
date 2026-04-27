# Firecrawl Complete Capability Reference

**SDK Version:** 4.22.0 | **API Version:** v2 | **Base:** `https://api.firecrawl.dev/v2/`

---

## Core Endpoints

### 1. Scrape — `scrape(url, formats=[...])`
Single-page extraction with JS rendering, proxy rotation, caching.

**Formats:** markdown, html, rawHtml, screenshot, links, images, json (+4 credits), summary, branding, audio, changeTracking

**Key params:** `onlyMainContent`, `waitFor` (CSS selector), `mobile`, `location.country`, `proxy` ("basic"|"enhanced"), `maxAge`/`storeInCache`, `parsers` (PDF: fast/auto/ocr), `actions` (click/write/press/scroll/screenshot/wait)

### 2. Crawl — `crawl(url, limit, max_discovery_depth, ...)`
Recursive site-wide scraping. SDK auto-polls.

**Key params:** `includePaths`/`excludePaths` (regex), `sitemap` (include/skip/only), `delay`, `maxConcurrency`, `scrapeOptions` (applied per-page), `webhook`, `prompt` (natural language → auto-generate crawl options)

**Job mgmt:** `start_crawl()`, `get_crawl_status()`, `cancel_crawl()`, `get_crawl_errors()`

### 3. Search — `search(query, limit, sources, categories, ...)`
Web search + optional full-content scrape in one call.

**Sources:** `["web"]`, `["news"]`, `["images"]`, or combinations
**Categories:** `"github"`, `"research"` (arXiv, Nature, IEEE, PubMed), `"pdf"`
**Time filter:** `tbs` param — `qdr:h` (hour), `qdr:d` (day), `qdr:w` (week), `qdr:m` (month), `qdr:y` (year)
**Pricing:** 2 credits / 10 results + per-result scrape costs if scrapeOptions used

### 4. Map — `map(url, limit, search)`
Fast URL discovery from sitemaps + SERP + cache. 1 credit flat.

**Key params:** `search` (relevance filter), `includeSubdomains`, `ignoreQueryParameters`

### 5. Extract — `extract(urls, prompt, schema, ...)`
LLM-powered structured data extraction. Supports `/*` wildcards for domain-wide discovery.

**Key params:** `schema` (JSON Schema), `enableWebSearch`, `agent={"model": "FIRE-1"}` (browser-based nav)
**Pricing:** Dynamic — 15 tokens = 1 credit

### 6. Agent — `agent(prompt, model, schema, max_credits, ...)`
Autonomous web research. No URLs required — describe what you need.

**Models:**
| Model | Cost | Best For |
|-------|------|----------|
| spark-1-mini | 60% cheaper | Contact info, pricing, structured data |
| spark-1-pro | Standard | Complex multi-domain research |
| spark-1-fast | Instant | Simple retrieval, parallel batch |

**Key params:** `maxCredits` (spending cap), `webhook`, `urls` (optional focus)
**Free:** 5 daily runs on all plans

### 7. Interact — `interact(job_id, code/prompt, language, timeout)`
Continue interacting with a live browser from a previous scrape.

**Code mode:** Execute Playwright (Python/JS/Bash) in the live session
**Prompt mode:** Natural language browser control via AI
**Persistent profiles:** Cookies/localStorage survive across sessions
**Terminate:** `stop_interaction(job_id)`

### 8. Batch Scrape — `batch_scrape(urls, formats, ...)`
Parallel scrape of multiple URLs. SDK auto-polls.

**Job mgmt:** `start_batch_scrape()`, `get_batch_scrape_status()`, `cancel_batch_scrape()`

---

## Browser Sandbox

`browser(ttl, activity_ttl, profile)` → creates cloud-hosted Chromium session.

**Returns:** `session_id`, `cdp_url` (WebSocket for CDP), `liveViewUrl`, `interactiveLiveViewUrl`
**Execute:** `browser_execute(session_id, code, language)` — Python/JS/Bash
**Manage:** `list_browsers(status)`, `delete_browser(session_id)`
**Pricing:** 2 credits/minute. Max 20 concurrent sessions.

Connect local Playwright to `cdp_url` for full programmatic control — cloud Playwright without infrastructure.

---

## Change Tracking

Add `changeTracking` to `formats` array (requires `markdown` too).

**Modes:**
| Mode | Description | Extra Cost |
|------|-------------|------------|
| git-diff | Line-level unified diff | Free |
| json | Schema-based field comparison | +5 credits/page |

**Key params:** `tag` (separate tracking histories), `schema` (json mode)
**Behavior:** Compares against last snapshot for URL. Snapshots never expire. Scoped per team.

---

## Document Parsing

| Format | Modes | Notes |
|--------|-------|-------|
| PDF | fast (text), auto (text+OCR), ocr (forced) | Rust v2 engine, 3x faster |
| DOCX/DOC | — | Structure preserved |
| XLSX/XLS | — | HTML tables, sheet separation |
| YouTube | — | Transcript extraction |
| Google Docs/Slides | — | Direct Drive URL scraping |

---

## MCP Server

```bash
claude mcp add firecrawl --url https://mcp.firecrawl.dev/YOUR-API-KEY/v2/mcp
```

12 tools: `firecrawl_scrape`, `firecrawl_map`, `firecrawl_search`, `firecrawl_crawl`, `firecrawl_check_crawl_status`, `firecrawl_extract`, `firecrawl_agent`, `firecrawl_agent_status`, `firecrawl_browser_create`, `firecrawl_browser_execute`, `firecrawl_browser_delete`, `firecrawl_browser_list`

---

## Webhooks

Supported on: Crawl, Batch Scrape, Extract, Agent

```json
{"webhook": {"url": "https://...", "events": ["completed"], "headers": {}}}
```

HMAC-SHA256 signed (`X-Firecrawl-Signature`). 3 retries at 1/5/15 min intervals.

---

## SDK Method Reference

| Method | Description |
|--------|-------------|
| `scrape(url, formats)` | Single-page scrape |
| `crawl(url, limit, ...)` | Blocking crawl |
| `start_crawl(url, ...)` | Async crawl |
| `get_crawl_status(id)` | Poll crawl |
| `cancel_crawl(id)` | Cancel crawl |
| `map(url, limit)` | URL discovery |
| `search(query, limit)` | Web search + scrape |
| `batch_scrape(urls, formats)` | Blocking batch |
| `start_batch_scrape(urls)` | Async batch |
| `extract(urls, prompt, schema)` | Blocking extract |
| `start_extract(urls, ...)` | Async extract |
| `agent(prompt, model, schema)` | Blocking agent |
| `start_agent(prompt, ...)` | Async agent |
| `cancel_agent(id)` | Cancel agent |
| `interact(id, code/prompt)` | Browser interaction |
| `stop_interaction(id)` | End interaction |
| `browser(ttl, profile)` | Create browser session |
| `browser_execute(id, code)` | Execute in browser |
| `list_browsers(status)` | List sessions |
| `delete_browser(id)` | Close session |
| `get_credit_usage()` | Credit balance |
| `get_token_usage()` | Token stats |
| `get_queue_status()` | Queue status |

---

## Pricing

| Operation | Cost | Modifiers |
|-----------|------|-----------|
| Scrape | 1 credit/page | +4 JSON, +4 enhanced proxy |
| Crawl | 1 credit/page | Same per-page modifiers |
| Search | 2 credits/10 results | + per-result scrape costs |
| Map | 1 credit/request | Flat |
| Extract | Dynamic (15 tok = 1 credit) | — |
| Agent | Dynamic | maxCredits cap available |
| Browser | 2 credits/minute | — |
| Change Tracking (json) | +5 credits/page | git-diff: free |
| PDF | 1 credit/page | — |

**Plans:** Free (500 lifetime), Hobby ($16/mo, 3K), Standard ($83/mo, 100K), Growth ($333/mo, 500K)
