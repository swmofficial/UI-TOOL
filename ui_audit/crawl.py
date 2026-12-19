"""Crawl: a same-origin breadth-first walk that extracts one element table per page.

    The styling of one card is UI; 300 cards with no pagination is UX.

The whole crawl and extraction runs in Python through the Playwright sync API -- the
extraction JS is handed to ``page.evaluate`` as a string. One language, one process, no
Node side-car.

Playwright is imported lazily inside :func:`crawl`, so the rest of the package
(scoring, census, report) imports and runs with no browser installed. That is what lets
the selftest be browser-free.
"""

from __future__ import annotations

from collections import deque
from typing import Any, Callable, Dict, List, Optional, Set
from urllib.parse import urldefrag, urljoin, urlparse, urlunparse

from .extract import EXTRACT_JS, MAX_ELEMENTS_PER_PAGE
from .manners import Manners

#: Never queue these -- they are not pages.
SKIP_EXTENSIONS = (
    ".pdf", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".ico", ".avif",
    ".zip", ".gz", ".tar", ".rar", ".dmg", ".exe", ".apk",
    ".mp3", ".mp4", ".webm", ".mov", ".avi", ".wav",
    ".css", ".js", ".mjs", ".json", ".xml", ".rss", ".atom", ".txt",
    ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".csv",
    ".woff", ".woff2", ".ttf", ".otf", ".eot",
)

SKIP_SCHEMES = ("mailto:", "tel:", "javascript:", "sms:", "data:", "blob:", "ftp:")

LINKS_JS = """
() => Array.from(document.querySelectorAll('a[href]'))
        .map(a => a.href)
        .filter(h => h && (h.startsWith('http://') || h.startsWith('https://')))
        .slice(0, 400)
"""


def normalise(url: str) -> str:
    """Canonical form for dedupe: no fragment, lowercase host, no trailing slash."""
    url, _ = urldefrag(url or "")
    parsed = urlparse(url)
    path = parsed.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")
    return urlunparse(
        (parsed.scheme.lower(), parsed.netloc.lower(), path, "", parsed.query, "")
    )


def host_key(url: str) -> str:
    """Host without ``www.`` and without a port, for same-origin comparison."""
    netloc = urlparse(url).netloc.lower()
    if "@" in netloc:
        netloc = netloc.split("@", 1)[1]
    netloc = netloc.split(":", 1)[0]
    return netloc[4:] if netloc.startswith("www.") else netloc


def is_crawlable(url: str, origin: str, same_origin: bool = True) -> bool:
    """Is this a same-origin HTML page we should visit?"""
    if not url:
        return False
    lowered = url.lower()
    if lowered.startswith(SKIP_SCHEMES):
        return False
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return False
    if same_origin and host_key(url) != host_key(origin):
        return False
    return not parsed.path.lower().endswith(SKIP_EXTENSIONS)


def crawl(
    start_url: str,
    max_pages: int = 20,
    timeout_ms: int = 20000,
    settle_ms: int = 600,
    headless: bool = True,
    viewport: Dict[str, int] | None = None,
    same_origin: bool = True,
    on_page: Optional[Callable[[str, int, int], None]] = None,
    respect_robots: bool = False,
    pause_ms: int = 0,
    on_refused: Optional[Callable[[str], None]] = None,
) -> List[Dict[str, Any]]:
    """Walk up to ``max_pages`` same-origin pages and extract every visible element.

    Returns a list of ``{"url", "title", "elements"}`` dicts. A page that fails to load
    is returned with an ``error`` key and an empty element list rather than aborting the
    crawl -- one dead link should not cost you the audit.

    With ``respect_robots``, pages robots.txt disallows are never requested and are not in
    the result (``on_refused`` hears about one the crawl was sent to); ``pause_ms`` is the
    least time between two page requests, redirects included.
    """
    from playwright.sync_api import sync_playwright  # lazy: keeps the package browser-free

    viewport = viewport or {"width": 1366, "height": 900}
    start_url = start_url if "://" in start_url else "https://" + start_url

    queue: deque = deque([normalise(start_url)])
    seen: Set[str] = {normalise(start_url)}
    pages: List[Dict[str, Any]] = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        context = browser.new_context(viewport=viewport)
        page = context.new_page()
        page.set_default_timeout(timeout_ms)
        manners = Manners(context, page, respect_robots, pause_ms) if respect_robots or pause_ms else None

        while queue and len(pages) < max_pages:
            url = queue.popleft()
            if on_page:
                on_page(url, len(pages) + 1, max_pages)

            record: Dict[str, Any] = {"url": url, "title": "", "elements": []}
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                try:
                    page.wait_for_load_state("networkidle", timeout=min(timeout_ms, 8000))
                except Exception:
                    pass  # networkidle never settles on plenty of real sites

                # Nudge lazy content into rendering, then measure from the top.
                try:
                    page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
                    page.wait_for_timeout(settle_ms)
                    page.evaluate("() => window.scrollTo(0, 0)")
                    page.wait_for_timeout(150)
                except Exception:
                    pass

                record["title"] = page.title() or ""
                record["elements"] = page.evaluate(EXTRACT_JS, MAX_ELEMENTS_PER_PAGE) or []

                if len(pages) + len(queue) + 1 < max_pages * 3:
                    for href in page.evaluate(LINKS_JS) or []:
                        candidate = normalise(urljoin(url, href))
                        if candidate in seen:
                            continue
                        if not is_crawlable(candidate, start_url, same_origin):
                            continue
                        if manners and not manners.allowed(candidate):
                            seen.add(candidate)
                            continue
                        seen.add(candidate)
                        queue.append(candidate)
            except Exception as exc:  # noqa: BLE001 -- one bad page must not end the crawl
                record["error"] = "{}: {}".format(type(exc).__name__, exc)

            if manners:
                manners.touch()
                if manners.refused:  # robots.txt said no: not a page of this audit
                    if on_refused:
                        on_refused(manners.refused[-1])
                    manners.refused.clear()
                    continue
            pages.append(record)

        context.close()
        browser.close()

    return pages


def crawl_or_exit(start_url: str, **kwargs) -> List[Dict[str, Any]]:
    """:func:`crawl` with a readable message when Playwright or Chromium is missing."""
    try:
        return crawl(start_url, **kwargs)
    except ImportError as exc:
        raise SystemExit(
            "Playwright is not installed.\n"
            "  pip install -r requirements.txt\n"
            "  playwright install chromium\n"
            "({})".format(exc)
        )
    except Exception as exc:  # noqa: BLE001
        message = str(exc)
        if "Executable doesn" in message or "playwright install" in message:
            raise SystemExit(
                "Chromium is not installed for Playwright. Run:\n"
                "  playwright install chromium"
            )
        raise
