"""
Global Firecrawl client wrapper.

Resolves API key in this order (never echoed to stdout/stderr):
  1. FIRECRAWL_API_KEY env var
  2. ~/.config/firecrawl/api_key file

Persists results under ./firecrawl_records/ in the current working directory
unless FIRECRAWL_OUTPUT_DIR is set.
"""

import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


def _resolve_api_key() -> str:
    key = os.environ.get("FIRECRAWL_API_KEY")
    if key:
        return key.strip()

    key_file = Path.home() / ".config" / "firecrawl" / "api_key"
    if key_file.is_file():
        try:
            return key_file.read_text(encoding="utf-8").strip()
        except OSError:
            pass

    raise RuntimeError(
        "Firecrawl API key not found. Set one of:\n"
        "  export FIRECRAWL_API_KEY=fc-...\n"
        "  echo 'fc-...' > ~/.config/firecrawl/api_key && chmod 600 ~/.config/firecrawl/api_key"
    )


def _output_base() -> Path:
    override = os.environ.get("FIRECRAWL_OUTPUT_DIR")
    if override:
        return Path(override)
    return Path.cwd() / "firecrawl_records"


def _to_dict(obj):
    if obj is None:
        return None
    if isinstance(obj, (dict, list, str, int, float, bool)):
        return obj
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if hasattr(obj, "__dict__"):
        return obj.__dict__
    return obj


class FirecrawlClient:
    """Thin Firecrawl v2 SDK wrapper with vault-free auth and project-local persistence."""

    def __init__(self):
        try:
            from firecrawl import Firecrawl
        except ImportError as e:
            raise RuntimeError(
                "firecrawl-py not installed. Run: pip install firecrawl-py"
            ) from e
        self._app = Firecrawl(api_key=_resolve_api_key())

    # ------------------------------------------------------------------
    # Scrape / Map / Crawl / Batch
    # ------------------------------------------------------------------
    def scrape_page(self, url, formats=None, headers=None, actions=None, wait_for=None, **extra):
        kwargs = dict(extra)
        if formats:
            kwargs["formats"] = formats
        if headers:
            kwargs["headers"] = headers
        if actions:
            kwargs["actions"] = actions
        if wait_for is not None:
            kwargs["wait_for"] = wait_for
        return _to_dict(self._app.scrape(url, **kwargs))

    def map_site(self, url, limit=100, search=None, **extra):
        kwargs = {"limit": limit, **extra}
        if search:
            kwargs["search"] = search
        result = self._app.map(url, **kwargs)
        if hasattr(result, "links") and result.links:
            links = result.links
            if links and hasattr(links[0], "url"):
                return [lr.url for lr in links]
            return links
        return []

    def crawl_site(self, url, limit=50, max_depth=2, include_paths=None,
                   exclude_paths=None, scrape_options=None, **extra):
        kwargs = {"limit": limit, "max_discovery_depth": max_depth, **extra}
        if include_paths:
            kwargs["include_paths"] = include_paths
        if exclude_paths:
            kwargs["exclude_paths"] = exclude_paths
        if scrape_options:
            kwargs["scrape_options"] = scrape_options
        result = self._app.crawl(url, **kwargs)
        docs = result.data if hasattr(result, "data") and result.data else []
        return [_to_dict(d) for d in docs]

    def batch_scrape(self, urls, formats=None, **extra):
        kwargs = dict(extra)
        if formats:
            kwargs["formats"] = formats
        result = self._app.batch_scrape(urls, **kwargs)
        docs = result.data if hasattr(result, "data") and result.data else []
        return [_to_dict(d) for d in docs]

    # ------------------------------------------------------------------
    # Search / Extract / Agent
    # ------------------------------------------------------------------
    def search(self, query, limit=10, **kwargs):
        result = self._app.search(query, limit=limit, **kwargs)
        # SDK v2 returns SearchData with web/news/images attributes (each a list of result dicts)
        dump = _to_dict(result) if not isinstance(result, dict) else result
        if isinstance(dump, dict):
            merged = []
            for bucket in ("web", "news", "images"):
                items = dump.get(bucket) or []
                for item in items:
                    if isinstance(item, dict):
                        item = {**item, "_bucket": bucket}
                    merged.append(item)
            return merged
        return result if isinstance(result, list) else []

    def extract_structured(self, urls, prompt, schema=None, **extra):
        kwargs = {"prompt": prompt, **extra}
        if schema:
            kwargs["schema"] = schema
        return _to_dict(self._app.extract(urls, **kwargs))

    def agent(self, prompt, model="spark-1-mini", schema=None, max_credits=None, **extra):
        kwargs = {"model": model, **extra}
        if schema:
            kwargs["schema"] = schema
        if max_credits:
            kwargs["max_credits"] = max_credits
        return _to_dict(self._app.agent(prompt=prompt, **kwargs))

    # ------------------------------------------------------------------
    # Interact / Browser sandbox
    # ------------------------------------------------------------------
    def interact(self, job_id, code=None, prompt=None, language="python", timeout=30):
        kwargs = {"language": language, "timeout": timeout}
        if code:
            kwargs["code"] = code
        if prompt:
            kwargs["prompt"] = prompt
        return _to_dict(self._app.interact(job_id, **kwargs))

    def stop_interaction(self, job_id):
        self._app.stop_interaction(job_id)

    def browser_create(self, ttl=600, profile_name=None):
        kwargs = {"ttl": ttl}
        if profile_name:
            kwargs["profile"] = {"name": profile_name, "save_changes": True}
        return _to_dict(self._app.browser(**kwargs))

    def browser_execute(self, session_id, code, language="python"):
        return _to_dict(self._app.browser_execute(session_id, code=code, language=language))

    def browser_list(self, status=None):
        result = self._app.list_browsers(status=status)
        return result if isinstance(result, list) else []

    def browser_delete(self, session_id):
        self._app.delete_browser(session_id)

    # ------------------------------------------------------------------
    # Change tracking
    # ------------------------------------------------------------------
    def scrape_with_change_tracking(self, url, mode="git-diff", tag=None, schema=None):
        formats = ["markdown", "changeTracking"]
        ct_opts = {"modes": [mode]}
        if tag:
            ct_opts["tag"] = tag
        if schema and mode == "json":
            ct_opts["schema"] = schema
        return _to_dict(self._app.scrape(url, formats=formats, change_tracking=ct_opts))

    # ------------------------------------------------------------------
    # Account / persistence
    # ------------------------------------------------------------------
    def get_credit_usage(self):
        return _to_dict(self._app.get_credit_usage())

    def get_queue_status(self):
        return _to_dict(self._app.get_queue_status())

    def save_results(self, results, domain, label=None) -> Path:
        safe_domain = domain.replace("://", "_").replace("/", "_").strip("_")
        out_dir = _output_base() / safe_domain
        out_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
        suffix = f"_{label}" if label else ""
        out_path = out_dir / f"{timestamp}{suffix}.json"

        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, default=str)

        logger.info("Saved results to %s", out_path)
        return out_path
