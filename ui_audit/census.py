"""Component census -- what components exist, what they are for, and where.

    The styling of one card is UI; 300 cards with no pagination is UX.

The census stays on the UI side of that boundary because it is a *static count*, not a
flow judgement. It answers "what is on this site and how often", never "is this the
right thing to show the user here" -- that question belongs to the UX tool.

Purpose is inferred from signal rules, in order of how strongly each signal implies a
purpose: a password field means authentication no matter what it is called, whereas a
repeated class name only means a card grid once it repeats enough times to be a grid.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any, Dict, List, Tuple

from .extract import is_button, is_text_field, tag_of

#: Star glyphs used for ratings when no semantic markup exists.
STAR_RE = re.compile("[★☆⭐⭑✩✪✫✬✭✮✯]")

RATING_CLASS_RE = re.compile(r"testimonial|review|rating|stars?", re.I)
CARD_CLASS_RE = re.compile(r"card|tile|product|item|post|listing", re.I)
SEARCH_RE = re.compile(r"search", re.I)

#: A rating block needs at least this many star-ish elements before it is real.
MIN_RATING_ELEMENTS = 3

#: A card class must repeat at least this often, with real children, to be a grid.
MIN_CARD_REPEATS = 6
MIN_CARD_CHILDREN = 2

#: Seen on at least this share of crawled pages means the component is global.
GLOBAL_PAGE_SHARE = 0.8


def _page_components(elements) -> Tuple[Counter, Dict[Tuple[str, str], set]]:
    """Component instances on one page, keyed by ``(type, purpose)``."""
    found: Counter = Counter()
    detail: Dict[Tuple[str, str], set] = defaultdict(set)

    rating_elements = 0
    card_tokens: Counter = Counter()

    for el in elements or []:
        tag = tag_of(el)
        el_type = str(el.get("type") or "").lower()
        role = str(el.get("role") or "").lower()
        cls = str(el.get("cls") or "")
        placeholder = str(el.get("placeholder") or "")
        aria = str(el.get("ariaLabel") or "")

        # Authentication -- the strongest single signal on any page.
        if tag == "INPUT" and el_type == "password":
            found[("input[type=password]", "Login / Auth")] += 1

        # Search.
        if (
            (tag == "INPUT" and el_type == "search")
            or role == "search"
            or (
                tag in ("INPUT", "TEXTAREA", "FORM")
                and SEARCH_RE.search(placeholder + " " + aria)
            )
        ):
            found[("search field", "Search")] += 1

        # Landmarks.
        if tag == "NAV" or role == "navigation":
            found[("nav / role=navigation", "Navigation")] += 1
        if tag == "HEADER":
            found[("header", "Page header landmark")] += 1
        if tag == "FOOTER":
            found[("footer", "Page footer landmark")] += 1

        # Ratings / testimonials -- counted, then confirmed below.
        if STAR_RE.search(str(el.get("text") or "")) or RATING_CLASS_RE.search(cls):
            rating_elements += 1

        # Card-ish repeats -- counted per class token, then confirmed below.
        if (el.get("childEls") or 0) >= MIN_CARD_CHILDREN:
            for token in cls.lower().split():
                if CARD_CLASS_RE.search(token):
                    card_tokens[token] += 1

        # Controls.
        if is_button(el):
            found[("button", "Button / CTA")] += 1
        elif is_text_field(el):
            found[("form field", "Form field")] += 1

    if rating_elements >= MIN_RATING_ELEMENTS:
        found[("rating / testimonial block", "Testimonials / Ratings")] += rating_elements

    for token, count in card_tokens.items():
        if count >= MIN_CARD_REPEATS:
            key = ("repeated card block", "Card grid")
            found[key] += count
            detail[key].add("." + token)

    return found, detail


def build_census(pages) -> List[Dict[str, Any]]:
    """Aggregate the per-page component counts across a whole crawl.

    A component is **global** when it appears on at least
    ``GLOBAL_PAGE_SHARE`` of crawled pages (a header, a nav, a search box), and
    **local** otherwise (a login form, a product grid).
    """
    pages = list(pages or [])
    total_pages = len(pages) or 1

    instances: Counter = Counter()
    page_hits: Counter = Counter()
    details: Dict[Tuple[str, str], set] = defaultdict(set)
    examples: Dict[Tuple[str, str], List[str]] = defaultdict(list)

    for page in pages:
        found, detail = _page_components(page.get("elements"))
        for key, count in found.items():
            instances[key] += count
            page_hits[key] += 1
            if len(examples[key]) < 5:
                examples[key].append(page.get("url", ""))
        for key, tokens in detail.items():
            details[key].update(tokens)

    rows: List[Dict[str, Any]] = []
    for key, count in instances.items():
        component_type, purpose = key
        pages_seen = page_hits[key]
        share = pages_seen / total_pages
        rows.append(
            {
                "type": component_type,
                "purpose": purpose,
                "pages": pages_seen,
                "page_share": round(share, 2),
                "scope": "global" if share >= GLOBAL_PAGE_SHARE else "local",
                "instances": count,
                "detail": ", ".join(sorted(details.get(key, ()))),
                "examples": examples[key],
            }
        )

    rows.sort(key=lambda r: (r["scope"] != "global", -r["instances"], r["purpose"]))
    return rows
