"""Scoring: the four static UI checks.

    The styling of one card is UI; 300 cards with no pagination is UX.

This module answers one question only -- "does it look right?" -- element by element:

1. Typography scale ....... how many distinct rendered font-sizes exist
2. Colour entropy ......... how many distinct text colours and button treatments
3. Spacing / density ...... line-height, padding-scale sprawl, cramped controls
4. Component consistency .. one logical component rendered several different ways

Everything *relational* is deliberately out of scope and belongs to the UX tool:
unbounded lists and pagination, CTA competition, form friction, nav duplication,
information-architecture and taxonomy smells. This module never looks at flow.

The thresholds below are tuned, not arbitrary -- they are stated as module constants
so a reviewer can argue with a number instead of reverse-engineering an if-chain.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any, Dict, List, Sequence, Tuple

from .extract import (
    bucket_font_size,
    class_tokens,
    is_button,
    is_control,
    iter_elements,
    line_height_ratio,
    norm_color,
    radius_bucket,
    tag_of,
    text_color_key,
)
from .schema import Finding, health_score, sort_findings

# --------------------------------------------------------------------- thresholds

#: Distinct font sizes: (lower bound, severity). A healthy type scale is <= 6.
TYPE_SCALE_BANDS = ((15, "high"), (10, "medium"), (7, "low"))

#: Two distinct sizes closer than this are an ad-hoc pair (15px next to 16px).
NEAR_DUPLICATE_PX = 1.0

#: Distinct text colours.
TEXT_COLOUR_BANDS = ((17, "high"), (11, "medium"), (7, "low"))

#: Distinct button treatments (bg, colour, border width, border colour, radius).
BUTTON_STYLE_BANDS = ((8, "high"), (5, "medium"), (3, "low"))

#: A body text block below this line-height ratio is uncomfortably tight.
TIGHT_LINE_HEIGHT = 1.4

#: Tags that can hold a block of body copy.
BODY_TAGS = ("P", "LI", "BLOCKQUOTE", "TD", "SPAN", "A", "DIV")

#: A body block needs at least this much own text, at a body-ish size.
BODY_MIN_TEXT_LEN = 20
BODY_FONT_SIZE_RANGE = (10.0, 22.0)

#: Share of eligible body blocks that are tight: (lower bound, severity).
TIGHT_SHARE_BANDS = ((0.40, "high"), (0.15, "medium"))

#: Distinct padding tuples. Four axes multiply, so the bands are deliberately generous.
PADDING_SCALE_BANDS = ((51, "high"), (31, "medium"), (16, "low"))

#: (padT + padB) / fontSize below this is a cramped control.
CRAMPED_RATIO = 0.3
CRAMPED_SHARE_MEDIUM = 0.34

#: Class tokens that read like a component rather than a utility.
COMPONENTISH_RE = re.compile(
    r"btn|button|cta|card|tile|badge|chip|pill|tag|nav|menu|item|link|field|input|"
    r"label|title|heading|hero|price|product|avatar|thumb|alert|modal",
    re.I,
)

#: Any token used at least this often is worth checking even if it is not componentish.
COMPONENT_MIN_USES = 8

#: A token needs at least this many elements before drift means anything.
COMPONENT_MIN_ELEMENTS = 3

#: Distinct fingerprints for one token: (lower bound, severity).
COMPONENT_DRIFT_BANDS = ((5, "high"), (3, "medium"))

#: Atomic-CSS utilities (Tailwind and friends) are not components and would otherwise
#: dominate the drift check -- one `text-sm` legitimately renders many ways.
UTILITY_RE = re.compile(
    r"^(?:sm|md|lg|xl|2xl|hover|focus|active|group|dark):|"
    r"^[mp][trblxy]?-|"
    r"^(?:w|h|min|max|top|left|right|bottom|inset|z|order|basis|grow|shrink)-|"
    r"^(?:flex|grid|col|row|gap|space|justify|items|content|self|place|float|clear)-|"
    r"^(?:text|bg|border|rounded|shadow|opacity|font|leading|tracking|uppercase|"
    r"lowercase|capitalize|truncate|hidden|block|inline|absolute|relative|fixed|sticky)-",
    re.I,
)

MAX_LOCATIONS = 5


def _band(value: float, bands: Sequence[Tuple[float, str]]) -> str:
    """First severity whose lower bound ``value`` reaches, else empty string."""
    for lower, severity in bands:
        if value >= lower:
            return severity
    return ""


def _locations(urls) -> List[str]:
    out = sorted({u for u in urls if u})
    return out[:MAX_LOCATIONS]


# --------------------------------------------------------------------- typography

def score_typography(pages) -> Tuple[List[Finding], Dict[str, Any]]:
    """Count distinct rendered font-sizes, and spot near-duplicate pairs.

    A raw count alone misses the most telling smell: two sizes 1px apart. Nobody
    designs a 15px/16px pair on purpose, it is what happens when there is no scale.
    """
    counts: Counter = Counter()
    where: Dict[float, set] = defaultdict(set)
    text_elements = 0

    for url, el in iter_elements(pages):
        if (el.get("textLen") or 0) <= 0:
            continue
        size = bucket_font_size(el.get("fontSize") or 0)
        if size < 4 or size > 200:
            continue
        text_elements += 1
        counts[size] += 1
        where[size].add(url)

    sizes = sorted(counts)
    distinct = len(sizes)

    near: List[List[float]] = []
    for i, a in enumerate(sizes):
        for b in sizes[i + 1:]:
            if b - a > NEAR_DUPLICATE_PX:
                break
            near.append([a, b])

    stats = {
        "distinct_font_sizes": distinct,
        "sizes_px": sizes,
        "near_duplicate_pairs": near,
        "text_elements": text_elements,
        "top_sizes": [
            {"px": s, "elements": c} for s, c in counts.most_common(12)
        ],
    }

    severity = _band(distinct, TYPE_SCALE_BANDS)
    if not severity:
        return ([], stats)
    if severity == "low" and near:
        severity = "medium"

    pair_note = ""
    if near:
        shown = ", ".join("{}/{}px".format(a, b) for a, b in near[:4])
        pair_note = " {} near-duplicate pair(s) such as {} indicate sizes set ad hoc rather than from a scale.".format(
            len(near), shown
        )

    finding = Finding(
        severity=severity,
        impact=(
            "{} distinct font sizes are rendered across {} page(s). Hierarchy stops "
            "reading as hierarchy once sizes multiply: users cannot tell what is a "
            "heading, a label or body copy, and every new screen needs a fresh "
            "judgement call.{}".format(distinct, len(pages), pair_note)
        ),
        effort="medium",
        fix=(
            "Define a type scale of 5-6 steps as CSS custom properties (for example "
            "12/14/16/20/24/32px) and replace every hard-coded font-size with a token. "
            "Collapse near-duplicate sizes onto the nearest step first -- that alone "
            "usually removes a third of the sprawl."
        ),
        id="ui.type.scale",
        category="Typography",
        evidence=stats,
        locations=_locations(u for s in sizes for u in where[s]),
    )
    return ([finding], stats)


# ------------------------------------------------------------------------- colour

def _button_fingerprint(el: Dict[str, Any]) -> Tuple:
    """What a user actually perceives as a button treatment."""
    return (
        norm_color(el.get("bg")),
        norm_color(el.get("color")),
        round(float(el.get("borderWidth") or 0), 1),
        norm_color(el.get("borderColor")),
        radius_bucket(el.get("borderRadius") or 0),
    )


def score_colour(pages) -> Tuple[List[Finding], Dict[str, Any]]:
    """Distinct text colours, and distinct button treatments."""
    text_colours: Counter = Counter()
    colour_where: Dict[str, set] = defaultdict(set)
    buttons: Counter = Counter()
    button_where: Dict[Tuple, set] = defaultdict(set)
    button_sample: Dict[Tuple, str] = {}
    button_count = 0

    for url, el in iter_elements(pages):
        if (el.get("textLen") or 0) > 0:
            key = text_color_key(el.get("color"))
            if key:
                text_colours[key] += 1
                colour_where[key].add(url)
        if is_button(el):
            button_count += 1
            fp = _button_fingerprint(el)
            buttons[fp] += 1
            button_where[fp].add(url)
            button_sample.setdefault(fp, (el.get("text") or el.get("cls") or "")[:40])

    findings: List[Finding] = []

    colour_stats = {
        "distinct_text_colours": len(text_colours),
        "top_text_colours": [
            {"colour": c, "elements": n} for c, n in text_colours.most_common(12)
        ],
    }
    severity = _band(len(text_colours), TEXT_COLOUR_BANDS)
    if severity:
        findings.append(
            Finding(
                severity=severity,
                impact=(
                    "{} distinct text colours are in use. Past a handful of greys and "
                    "one accent, colour stops carrying meaning: users can no longer "
                    "tell an emphasised word from a link from a disabled label, and "
                    "contrast becomes impossible to keep under control."
                    .format(len(text_colours))
                ),
                effort="medium",
                fix=(
                    "Reduce to a text palette of about 5: primary, secondary/muted, "
                    "disabled, link, and one accent (plus inverse for dark surfaces). "
                    "Define them as tokens and map each existing colour onto the "
                    "nearest one -- most of the sprawl is near-identical greys."
                ),
                id="ui.colour.text",
                category="Colour",
                evidence=colour_stats,
                locations=_locations(
                    u for c, _ in text_colours.most_common(6) for u in colour_where[c]
                ),
            )
        )

    button_stats = {
        "distinct_button_styles": len(buttons),
        "buttons_seen": button_count,
        "treatments": [
            {
                "bg": fp[0],
                "colour": fp[1],
                "border": "{}px {}".format(fp[2], fp[3]),
                "radius": fp[4],
                "instances": n,
                "example": button_sample.get(fp, ""),
            }
            for fp, n in buttons.most_common(12)
        ],
    }
    severity = _band(len(buttons), BUTTON_STYLE_BANDS)
    if severity:
        findings.append(
            Finding(
                severity=severity,
                impact=(
                    "{} distinct button treatments across {} button-like elements. "
                    "When buttons do not share a look, users cannot learn what is "
                    "clickable, and the primary action stops standing out from the "
                    "secondary ones."
                    .format(len(buttons), button_count)
                ),
                effort="medium",
                fix=(
                    "Settle on three button treatments -- primary, secondary, tertiary/"
                    "text -- and one shared size ramp. Build them once as a component "
                    "(or a .btn class plus modifiers) and delete every bespoke button "
                    "style in favour of it."
                ),
                id="ui.colour.buttons",
                category="Colour",
                evidence=button_stats,
                locations=_locations(
                    u for fp, _ in buttons.most_common(6) for u in button_where[fp]
                ),
            )
        )

    stats = dict(colour_stats)
    stats.update(button_stats)
    return (findings, stats)


# ------------------------------------------------------------------------ spacing

def score_spacing(pages) -> Tuple[List[Finding], Dict[str, Any]]:
    """Line-height on body copy, padding-scale sprawl, and cramped controls.

    ``line-height: normal`` is counted and reported as context but never hard-flagged.
    It resolves to roughly 1.2 and is technically tight, but it is also the browser
    default on every unstyled element, so flagging it buries the real finding under
    hundreds of false positives.
    """
    eligible = 0
    tight_count = 0
    tight_examples: List[Dict[str, Any]] = []
    tight_where: set = set()
    normal_count = 0

    padding_tuples: Counter = Counter()

    controls = 0
    cramped_count = 0
    cramped_examples: List[Dict[str, Any]] = []
    cramped_where: set = set()

    for url, el in iter_elements(pages):
        tag = tag_of(el)
        font_size = float(el.get("fontSize") or 0)

        is_body_block = (
            tag in BODY_TAGS
            and (el.get("textLen") or 0) >= BODY_MIN_TEXT_LEN
            and BODY_FONT_SIZE_RANGE[0] <= font_size <= BODY_FONT_SIZE_RANGE[1]
        )
        if is_body_block:
            ratio, is_normal = line_height_ratio(el.get("lineHeight"), font_size)
            if is_normal:
                normal_count += 1
            elif ratio is not None:
                eligible += 1
                if ratio < TIGHT_LINE_HEIGHT:
                    tight_count += 1
                    tight_where.add(url)
                    if len(tight_examples) < 12:
                        tight_examples.append(
                            {
                                "tag": tag,
                                "fontSize": font_size,
                                "lineHeight": el.get("lineHeight"),
                                "ratio": ratio,
                                "text": el.get("text", ""),
                                "url": url,
                            }
                        )

        pads = (
            round(float(el.get("padT") or 0)),
            round(float(el.get("padR") or 0)),
            round(float(el.get("padB") or 0)),
            round(float(el.get("padL") or 0)),
        )
        if any(pads):
            padding_tuples[pads] += 1

        if is_control(el) and font_size > 0:
            controls += 1
            vertical = float(el.get("padT") or 0) + float(el.get("padB") or 0)
            if vertical / font_size < CRAMPED_RATIO:
                cramped_count += 1
                cramped_where.add(url)
                if len(cramped_examples) < 12:
                    cramped_examples.append(
                        {
                            "tag": tag,
                            "cls": (el.get("cls") or "")[:60],
                            "padY": round(vertical, 1),
                            "fontSize": font_size,
                            "h": el.get("h"),
                            "url": url,
                        }
                    )

    share = (tight_count / eligible) if eligible else 0.0
    cramped_share = (cramped_count / controls) if controls else 0.0

    stats = {
        "body_blocks_measured": eligible,
        "tight_body_blocks": tight_count,
        "tight_share": round(share, 3),
        "line_height_normal_blocks": normal_count,
        "distinct_padding_tuples": len(padding_tuples),
        "controls_measured": controls,
        "cramped_controls": cramped_count,
    }

    findings: List[Finding] = []

    if tight_count:
        findings.append(
            Finding(
                severity=_band(share, TIGHT_SHARE_BANDS) or "low",
                impact=(
                    "{} of {} measured body text blocks render below a {} line-height "
                    "ratio. Tight leading makes paragraphs physically harder to track "
                    "from line to line, and it is the most common reason a page feels "
                    "dense and unreadable on a phone."
                    .format(tight_count, eligible, TIGHT_LINE_HEIGHT)
                ),
                effort="low",
                fix=(
                    "Set a base line-height of 1.5 on body copy (1.2-1.3 is for large "
                    "headings only) and let it inherit, instead of setting pixel "
                    "line-heights per component."
                ),
                id="ui.spacing.lineheight",
                category="Spacing and density",
                evidence={
                    "tight_body_blocks": tight_count,
                    "body_blocks_measured": eligible,
                    "tight_share": round(share, 3),
                    "threshold_ratio": TIGHT_LINE_HEIGHT,
                    "line_height_normal_blocks": normal_count,
                    "note": (
                        "line-height:normal blocks are reported as context only, "
                        "never flagged"
                    ),
                    "examples": tight_examples,
                },
                locations=_locations(tight_where),
            )
        )

    severity = _band(len(padding_tuples), PADDING_SCALE_BANDS)
    if severity:
        findings.append(
            Finding(
                severity=severity,
                impact=(
                    "{} distinct padding combinations are in use. With no spacing "
                    "scale, rhythm drifts from component to component: nothing lines "
                    "up on a shared grid and every new element is a fresh guess."
                    .format(len(padding_tuples))
                ),
                effort="medium",
                fix=(
                    "Adopt a 4px or 8px spacing scale as tokens (4/8/12/16/24/32/48) "
                    "and round every existing padding to the nearest step. Keep it "
                    "honest with spacing utilities or a lint rule."
                ),
                id="ui.spacing.scale",
                category="Spacing and density",
                evidence={
                    "distinct_padding_tuples": len(padding_tuples),
                    "top_tuples": [
                        {"padding": list(t), "elements": n}
                        for t, n in padding_tuples.most_common(12)
                    ],
                },
                locations=_locations(p.get("url", "") for p in pages),
            )
        )

    if cramped_count >= 2:
        findings.append(
            Finding(
                severity="medium" if cramped_share >= CRAMPED_SHARE_MEDIUM else "low",
                impact=(
                    "{} of {} controls carry less vertical padding than {}x their font "
                    "size. Cramped buttons and inputs read as decoration rather than "
                    "controls, and they are hard to hit accurately on a touch screen."
                    .format(cramped_count, controls, CRAMPED_RATIO)
                ),
                effort="low",
                fix=(
                    "Give controls at least 0.5em vertical padding and a 44px minimum "
                    "target height, set once on a shared control class rather than per "
                    "instance."
                ),
                id="ui.spacing.cramped",
                category="Spacing and density",
                evidence={
                    "cramped_controls": cramped_count,
                    "controls_measured": controls,
                    "cramped_share": round(cramped_share, 3),
                    "ratio_threshold": CRAMPED_RATIO,
                    "examples": cramped_examples,
                },
                locations=_locations(cramped_where),
            )
        )

    return (findings, stats)


# ------------------------------------------------------------------- consistency

def _core_fingerprint(el: Dict[str, Any]) -> Tuple:
    """The visual identity of one element, ignoring size and position.

    Radius is bucketed so a 6px and a 6.4px corner are one treatment; everything else
    is compared as rendered.
    """
    return (
        norm_color(el.get("bg")),
        norm_color(el.get("color")),
        round(float(el.get("borderWidth") or 0), 1),
        norm_color(el.get("borderColor")),
        radius_bucket(el.get("borderRadius") or 0),
        str(el.get("fontWeight") or ""),
    )


def score_consistency(pages) -> Tuple[List[Finding], Dict[str, Any]]:
    """One logical component rendering several different ways.

    Elements are grouped by class token. A token is checked when it reads like a
    component name, or when it is used often enough that it clearly is one. Atomic-CSS
    utilities are excluded -- ``text-sm`` legitimately renders many ways and would
    otherwise swamp the signal.

    Several distinct fingerprints under one token is the symptom of a codebase with no
    shared component layer: the same card is restyled locally on every page that uses it.
    """
    by_token: Dict[str, List[Tuple[str, Dict[str, Any]]]] = defaultdict(list)

    for url, el in iter_elements(pages):
        for token in class_tokens(el):
            if len(token) < 2 or UTILITY_RE.search(token):
                continue
            by_token[token].append((url, el))

    drift: List[Dict[str, Any]] = []
    tokens_checked = 0

    for token, entries in by_token.items():
        if len(entries) < COMPONENT_MIN_ELEMENTS:
            continue
        componentish = bool(COMPONENTISH_RE.search(token))
        if not (componentish or len(entries) >= COMPONENT_MIN_USES):
            continue
        tokens_checked += 1

        fingerprints: Counter = Counter()
        where: set = set()
        for url, el in entries:
            fingerprints[_core_fingerprint(el)] += 1
            where.add(url)

        if len(fingerprints) < COMPONENT_DRIFT_BANDS[-1][0]:
            continue

        drift.append(
            {
                "token": token,
                "instances": len(entries),
                "distinct_treatments": len(fingerprints),
                "severity": _band(len(fingerprints), COMPONENT_DRIFT_BANDS),
                # Which rule let this token in. A token admitted purely on frequency is
                # a weaker signal than one named like a component, so say which it was.
                "admitted_by": "component-name" if componentish else "frequency",
                "pages": sorted(where)[:MAX_LOCATIONS],
                "treatments": [
                    {
                        "bg": fp[0],
                        "colour": fp[1],
                        "border": "{}px {}".format(fp[2], fp[3]),
                        "radius": fp[4],
                        "weight": fp[5],
                        "instances": n,
                    }
                    for fp, n in fingerprints.most_common(6)
                ],
            }
        )

    # Tokens named like components lead: a drifting .card is a real finding, whereas a
    # drifting .selected admitted on frequency alone is usually a state class.
    drift.sort(
        key=lambda d: (d["admitted_by"] != "component-name", -d["distinct_treatments"], d["token"])
    )

    stats = {
        "tokens_checked": tokens_checked,
        "drifting_components": len(drift),
        "worst": drift[0]["token"] if drift else None,
    }

    if not drift:
        return ([], stats)

    severity = "high" if any(d["severity"] == "high" for d in drift) else "medium"
    worst = drift[0]
    names = ", ".join(
        "{} ({} treatments)".format(d["token"], d["distinct_treatments"])
        for d in drift[:5]
    )

    finding = Finding(
        severity=severity,
        impact=(
            "{} component class(es) render with several different visual treatments -- "
            "worst is .{} with {} distinct treatments across {} instances. The same "
            "component looking different on different pages teaches users that visual "
            "similarity means nothing, and it multiplies the cost of every future "
            "design change: {}."
            .format(
                len(drift),
                worst["token"],
                worst["distinct_treatments"],
                worst["instances"],
                names,
            )
        ),
        effort="high",
        fix=(
            "Pick the canonical treatment for each of these components, build it once "
            "as a single shared component or class, and replace the local variants. "
            "Where variants are genuinely intended (primary vs secondary), make them "
            "explicit modifiers rather than one-off overrides."
        ),
        id="ui.consistency.component",
        category="Component consistency",
        evidence={"components": drift[:10]},
        locations=_locations(p for d in drift for p in d["pages"]),
    )
    return ([finding], stats)


# -------------------------------------------------------------------------- runner

def analyze(pages) -> Tuple[List[Finding], Dict[str, Any]]:
    """Run all four checks over a crawl result.

    ``pages`` is a list of ``{"url", "title", "elements"}`` dicts, as returned by
    :func:`ui_audit.crawl.crawl` -- or built by hand, which is how the browser-free
    selftest exercises this module.

    Returns ``(findings, summary)``. The summary carries the money line.
    """
    pages = list(pages or [])

    type_findings, type_stats = score_typography(pages)
    colour_findings, colour_stats = score_colour(pages)
    spacing_findings, spacing_stats = score_spacing(pages)
    consistency_findings, consistency_stats = score_consistency(pages)

    findings = sort_findings(
        type_findings + colour_findings + spacing_findings + consistency_findings
    )

    font_sizes = type_stats["distinct_font_sizes"]
    button_styles = colour_stats["distinct_button_styles"]
    text_colours = colour_stats["distinct_text_colours"]

    summary = {
        "pages": len(pages),
        "elements": sum(len(p.get("elements") or []) for p in pages),
        "font_sizes": font_sizes,
        "button_styles": button_styles,
        "text_colours": text_colours,
        "money_line": "{} font sizes · {} button styles · {} text colours".format(
            font_sizes, button_styles, text_colours
        ),
        "health_score": health_score(findings),
        "findings": len(findings),
        "typography": type_stats,
        "colour": colour_stats,
        "spacing": spacing_stats,
        "consistency": consistency_stats,
    }
    return (findings, summary)
