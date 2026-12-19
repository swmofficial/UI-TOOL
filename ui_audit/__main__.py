"""Command line entry point.

    The styling of one card is UI; 300 cards with no pagination is UX.

    python -m ui_audit https://example.com --max-pages 20 --out ./out
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from . import __version__
from .census import build_census
from .report import write_report
from .schema import SEVERITIES
from .score import analyze


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m ui_audit",
        description=(
            "Static UI audit: typography scale, colour entropy, spacing and density, "
            "component consistency, plus a component census. Relational problems "
            "(pagination, CTA competition, form friction, IA) are the UX tool's job."
        ),
    )
    parser.add_argument("url", help="site to audit, e.g. https://example.com")
    parser.add_argument(
        "--max-pages", type=int, default=20, help="pages to crawl (default: 20)"
    )
    parser.add_argument(
        "--out", default="./out", help="output directory (default: ./out)"
    )
    parser.add_argument(
        "--timeout", type=int, default=20000, help="per-page timeout in ms (default: 20000)"
    )
    parser.add_argument(
        "--headed", action="store_true", help="run the browser headed, to watch the crawl"
    )
    parser.add_argument(
        "--allow-offsite", action="store_true", help="follow links off the starting host"
    )
    parser.add_argument(
        "--respect-robots", action="store_true", help="never request a page robots.txt disallows"
    )
    parser.add_argument(
        "--pause", type=int, default=0, metavar="MS",
        help="least time between two page requests in ms (default: 0)",
    )
    parser.add_argument("--quiet", action="store_true", help="only print the summary")
    parser.add_argument("--version", action="version", version="ui_audit " + __version__)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    # The money line contains a middot. Never let a legacy console codepage turn a
    # finished audit into a UnicodeEncodeError on the last line.
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, OSError):
        pass

    from .crawl import crawl_or_exit  # imported here so --help works with no Playwright

    def progress(url: str, index: int, total: int) -> None:
        if not args.quiet:
            print("  [{}/{}] {}".format(index, total, url), flush=True)

    if not args.quiet:
        print("Crawling {} (max {} pages)".format(args.url, args.max_pages), flush=True)

    pages = crawl_or_exit(
        args.url,
        max_pages=args.max_pages,
        timeout_ms=args.timeout,
        headless=not args.headed,
        same_origin=not args.allow_offsite,
        on_page=progress,
        respect_robots=args.respect_robots,
        pause_ms=max(0, args.pause),
        on_refused=lambda url: print("robots.txt disallows {}".format(url), file=sys.stderr),
    )

    failed = [p for p in pages if p.get("error")]
    measured = sum(len(p.get("elements") or []) for p in pages)
    if not measured:
        print(
            "No elements extracted from {} page(s). The site may have blocked the "
            "crawler or failed to render.".format(len(pages)),
            file=sys.stderr,
        )
        if failed:
            print("First error: {}".format(failed[0]["error"]), file=sys.stderr)
        return 2

    findings, summary = analyze(pages)
    census = build_census(pages)
    paths = write_report(args.url, findings, summary, census, out_dir=args.out)

    counts = {s: sum(1 for f in findings if f.severity == s) for s in SEVERITIES}
    # Counts first, score last. Every number in the money line can be checked against
    # the page itself; the 0-100 score cannot, so it follows as context rather than
    # leading and inviting an argument about the scoring instead of the findings.
    print("")
    print(summary["money_line"])
    print(
        "{} page(s), {} elements measured{}".format(
            len(pages), measured, ", {} failed to load".format(len(failed)) if failed else ""
        )
    )
    print(
        "{} finding(s): {}".format(
            len(findings),
            ", ".join("{} {}".format(counts[s], s) for s in SEVERITIES if counts[s])
            or "none",
        )
    )
    for finding in findings:
        print("  [{}] {}".format(finding.severity, finding.id))
    print("{} component type(s) in the census".format(len(census)))
    print("Health score: {}/100 (summary of the above, not a grade)".format(
        summary["health_score"]
    ))
    print("")
    print("Wrote {}".format(paths["json"]))
    print("Wrote {}".format(paths["html"]))
    if paths["pdf"]:
        print("Wrote {}".format(paths["pdf"]))
    else:
        print("Skipped PDF ({})".format(paths["pdf_error"] or "WeasyPrint unavailable"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
