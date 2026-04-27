#!/usr/bin/env python3
"""
/firecrawl CLI dispatcher.

Single entry point for all Firecrawl operations. Resolves the API key via
firecrawl_client._resolve_api_key() (env var → ~/.config/firecrawl/api_key).
Persists results under ./firecrawl_records/ unless
FIRECRAWL_OUTPUT_DIR is set.

Usage:
    python3 ~/.claude/skills/firecrawl/scripts/cli.py <command> [args]

Commands:
    scrape, map, crawl, search, extract, agent, batch, track,
    browser-create, browser-exec, browser-list, browser-delete, credits
"""

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from firecrawl_client import FirecrawlClient


def _domain(url: str) -> str:
    return urlparse(url).netloc or "unknown"


def _print_json(obj, output_file=None):
    text = json.dumps(obj, indent=2, default=str)
    if output_file:
        Path(output_file).write_text(text, encoding="utf-8")
        print(f"Wrote {output_file}")
    else:
        print(text)


def cmd_scrape(args):
    client = FirecrawlClient()
    formats = [args.format]
    result = client.scrape_page(args.url, formats=formats, wait_for=args.wait)
    saved = client.save_results(result, domain=_domain(args.url), label="scrape")
    print(f"Saved: {saved}")
    if args.output:
        _print_json(result, args.output)


def cmd_map(args):
    client = FirecrawlClient()
    urls = client.map_site(args.url, limit=args.limit, search=args.search)
    payload = {"url": args.url, "count": len(urls), "links": urls}
    saved = client.save_results(payload, domain=_domain(args.url), label="map")
    print(f"Saved: {saved}  ({len(urls)} URLs)")
    for u in urls[:25]:
        print(u)
    if len(urls) > 25:
        print(f"... and {len(urls) - 25} more")


def cmd_crawl(args):
    client = FirecrawlClient()
    pages = client.crawl_site(
        args.url,
        limit=args.limit,
        max_depth=args.depth,
        include_paths=[args.include] if args.include else None,
        exclude_paths=[args.exclude] if args.exclude else None,
    )
    saved = client.save_results(pages, domain=_domain(args.url), label="crawl")
    print(f"Saved: {saved}  ({len(pages)} pages)")


def cmd_search(args):
    client = FirecrawlClient()
    kwargs = {"limit": args.limit}
    if args.source:
        kwargs["sources"] = [args.source]
    if args.category:
        kwargs["categories"] = [args.category]
    if args.time:
        kwargs["tbs"] = f"qdr:{args.time}"
    results = client.search(args.query, **kwargs)
    saved = client.save_results(
        {"query": args.query, "results": results},
        domain="search",
        label=args.query.replace(" ", "_")[:40],
    )
    print(f"Saved: {saved}  ({len(results)} results)")
    for r in results[:10]:
        title = r.get("title") or r.get("url", "")
        url = r.get("url", "")
        print(f"  • {title}\n    {url}")


def cmd_extract(args):
    client = FirecrawlClient()
    urls = [u.strip() for u in args.urls.split(",") if u.strip()]
    schema = None
    if args.schema:
        fields = [f.strip() for f in args.schema.split(",") if f.strip()]
        schema = {"type": "object", "properties": {f: {"type": "string"} for f in fields}}
    result = client.extract_structured(urls, prompt=args.prompt, schema=schema)
    saved = client.save_results(result, domain=_domain(urls[0]), label="extract")
    print(f"Saved: {saved}")
    _print_json(result)


def cmd_agent(args):
    client = FirecrawlClient()
    result = client.agent(args.prompt, model=args.model, max_credits=args.max_credits)
    saved = client.save_results(result, domain="agent", label=args.model)
    print(f"Saved: {saved}")
    _print_json(result)


def cmd_batch(args):
    client = FirecrawlClient()
    urls = [
        line.strip()
        for line in Path(args.file).read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    if not urls:
        sys.exit(f"No URLs in {args.file}")
    pages = client.batch_scrape(urls, formats=[args.format])
    saved = client.save_results(pages, domain="batch", label=Path(args.file).stem)
    print(f"Saved: {saved}  ({len(pages)} pages from {len(urls)} URLs)")


def cmd_track(args):
    client = FirecrawlClient()
    result = client.scrape_with_change_tracking(args.url, mode=args.mode, tag=args.tag)
    saved = client.save_results(result, domain=_domain(args.url), label=f"track_{args.mode}")
    print(f"Saved: {saved}")


def cmd_browser_create(args):
    client = FirecrawlClient()
    session = client.browser_create(ttl=args.ttl, profile_name=args.profile)
    _print_json(session)


def cmd_browser_exec(args):
    client = FirecrawlClient()
    result = client.browser_execute(args.session_id, code=args.code, language=args.language)
    _print_json(result)


def cmd_browser_list(args):
    client = FirecrawlClient()
    sessions = client.browser_list(status=args.status)
    _print_json(sessions)


def cmd_browser_delete(args):
    client = FirecrawlClient()
    client.browser_delete(args.session_id)
    print(f"Deleted session {args.session_id}")


def cmd_credits(_args):
    client = FirecrawlClient()
    _print_json({
        "credits": client.get_credit_usage(),
        "queue": client.get_queue_status(),
    })


def build_parser():
    p = argparse.ArgumentParser(prog="firecrawl", description="Firecrawl v2 CLI")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("scrape")
    sp.add_argument("url")
    sp.add_argument("--format", default="markdown",
                    choices=["markdown", "html", "rawHtml", "json", "screenshot",
                             "links", "images", "summary", "branding", "audio"])
    sp.add_argument("--wait", type=int, default=None, help="ms to wait for JS")
    sp.add_argument("--output", default=None)
    sp.set_defaults(func=cmd_scrape)

    mp = sub.add_parser("map")
    mp.add_argument("url")
    mp.add_argument("--limit", type=int, default=200)
    mp.add_argument("--search", default=None)
    mp.set_defaults(func=cmd_map)

    cp = sub.add_parser("crawl")
    cp.add_argument("url")
    cp.add_argument("--limit", type=int, default=50)
    cp.add_argument("--depth", type=int, default=2)
    cp.add_argument("--include", default=None)
    cp.add_argument("--exclude", default=None)
    cp.set_defaults(func=cmd_crawl)

    se = sub.add_parser("search")
    se.add_argument("query")
    se.add_argument("--limit", type=int, default=10)
    se.add_argument("--source", choices=["web", "news", "images"], default=None)
    se.add_argument("--category", choices=["github", "research", "pdf"], default=None)
    se.add_argument("--time", choices=["h", "d", "w", "m", "y"], default=None)
    se.set_defaults(func=cmd_search)

    ex = sub.add_parser("extract")
    ex.add_argument("urls", help="comma-separated URLs (supports /* wildcards)")
    ex.add_argument("--prompt", required=True)
    ex.add_argument("--schema", default=None, help="comma-separated field names")
    ex.set_defaults(func=cmd_extract)

    ag = sub.add_parser("agent")
    ag.add_argument("prompt")
    ag.add_argument("--model", default="spark-1-mini",
                    choices=["spark-1-mini", "spark-1-pro", "spark-1-fast"])
    ag.add_argument("--max-credits", type=int, default=None)
    ag.set_defaults(func=cmd_agent)

    bt = sub.add_parser("batch")
    bt.add_argument("file")
    bt.add_argument("--format", default="markdown")
    bt.set_defaults(func=cmd_batch)

    tr = sub.add_parser("track")
    tr.add_argument("url")
    tr.add_argument("--mode", default="git-diff", choices=["git-diff", "json"])
    tr.add_argument("--tag", default=None)
    tr.set_defaults(func=cmd_track)

    bc = sub.add_parser("browser-create")
    bc.add_argument("--ttl", type=int, default=600)
    bc.add_argument("--profile", default=None)
    bc.set_defaults(func=cmd_browser_create)

    be = sub.add_parser("browser-exec")
    be.add_argument("session_id")
    be.add_argument("--code", required=True)
    be.add_argument("--language", default="python", choices=["python", "javascript", "bash"])
    be.set_defaults(func=cmd_browser_exec)

    bl = sub.add_parser("browser-list")
    bl.add_argument("--status", choices=["active", "closed"], default=None)
    bl.set_defaults(func=cmd_browser_list)

    bd = sub.add_parser("browser-delete")
    bd.add_argument("session_id")
    bd.set_defaults(func=cmd_browser_delete)

    cr = sub.add_parser("credits")
    cr.set_defaults(func=cmd_credits)

    return p


def main():
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
