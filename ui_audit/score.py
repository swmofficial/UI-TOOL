"""Scoring: the static UI checks.

    The styling of one card is UI; 300 cards with no pagination is UX.

This module answers one question only -- "does it look right?" -- element by element:

1. Typography scale ....... how many distinct rendered font-sizes exist
2. Colour entropy ......... how many distinct text colours and button treatments
3. Spacing / density ...... line-height, padding-scale sprawl, control density
4. Body text size ......... body copy rendering under critical print size
5. Target size ............ WCAG 2.2 SC 2.5.8, measured in absolute CSS px
6. Component consistency .. one logical component rendered several different ways

Everything *relational* is deliberately out of scope and belongs to the UX tool:
unbounded lists and pagination, CTA competition, form friction, nav duplication,
information-architecture and taxonomy smells. This module never looks at flow.

The thresholds below are tuned, not arbitrary -- they are stated as module constants
so a reviewer can argue with a number instead of reverse-engineering an if-chain.
Each one is tagged SOURCED or CONVENTION and states its unit; RESEARCH.md carries the
citations. The distinction is load-bearing: a CONVENTION threshold is our judgement and
the findings built on it must not be worded as though a study backs the number.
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
#
# PROVENANCE. Every threshold below is tagged SOURCED or CONVENTION, and every one
# states its unit. Full citations live in RESEARCH.md.
#
#   SOURCED     a named standard or peer-reviewed result supplies the number.
#   CONVENTION  craft judgement. Tuned and defensible, but no study stands behind the
#               value. A reviewer is entitled to argue with it, and nothing in this
#               module may imply otherwise.
#
# UNITS ARE NOT INTERCHANGEABLE. This module measures CSS pixels throughout.
#
#   CSS px          1/96 in; subtends ~0.0213 deg at the CSS reference viewing
#                   distance (96 dpi, ~28 in arm's length)
#   iOS pt          ~1/163 in          Android dp   1/160 in
#   typographic pt  1/72 in            deg visual angle   distance-dependent
#
# Apple's "44 pt" (~6.9 mm) and WCAG's "44 CSS px" (~11.6 mm) are different physical
# sizes that happen to share a number. Where a threshold is angular in origin, the
# assumed viewing distance is stated with it.

# --- Typography -------------------------------------------------------------------

#: CONVENTION. Distinct rendered font sizes: (lower bound, severity). Healthy is <= 6.
#: No empirical study establishes how many sizes is too many -- the modular-scale idea
#: (Bringhurst; Tim Brown) argues from typographic harmony, not from measured reading
#: performance. These bands are our judgement. Unit: count of distinct sizes.
TYPE_SCALE_BANDS = ((15, "high"), (10, "medium"), (7, "low"))

#: CONVENTION. Two distinct sizes closer than this are an ad-hoc pair (15px next to
#: 16px). Note this one is an argument about PROCESS, not perception: nobody designs
#: that pair deliberately, so it evidences an absent scale. It needs no perceptual
#: study because it does not claim a perceptual effect. Unit: CSS px.
NEAR_DUPLICATE_PX = 1.0

#: SOURCED (threshold) + DERIVED (the unit conversion is ours).
#: Critical print size -- the smallest text at which reading still runs at maximum
#: speed -- has a consensus value of 0.2 deg of visual angle, measured as x-height
#: (Legge & Bigelow 2011). Below it reading slows; it is not an accessibility failure.
#:
#: ASSUMED VIEWING DISTANCE: the CSS reference distance (~28 in / 96 dpi), where one
#: CSS px subtends ~0.0213 deg. Angular thresholds are meaningless without it -- a
#: phone held at 35 cm and a monitor at 60 cm need different physical sizes.
#:
#: The arithmetic below is OURS. Legge & Bigelow state the angle, not the CSS-px
#: conversion. Corroborated independently by Rello, Pielot & Marcos 2016, who found
#: readability flattening at 18 pt and recommended 18+ for text-heavy pages.
CRITICAL_PRINT_SIZE_DEG = 0.2
CSS_PX_VISUAL_ANGLE_DEG = 0.0213
#: CONVENTION. Representative x-height fraction for a UI sans-serif (Arial ~0.52,
#: Times ~0.45). Computed style does not expose a font's real x-height, so one
#: representative value stands in for all of them.
X_HEIGHT_FRACTION = 0.52

#: Body copy below this renders under critical print size. ~18 CSS px. Unit: CSS px.
BODY_MIN_CPS_PX = round(
    CRITICAL_PRINT_SIZE_DEG / CSS_PX_VISUAL_ANGLE_DEG / X_HEIGHT_FRACTION
)

#: CONVENTION. Share of body blocks under critical print size: (bound, severity).
#: Capped at medium on purpose -- 16px is the browser default, and falling under CPS
#: costs reading speed rather than causing a failure. This is an optimisation finding.
CPS_SHARE_MEDIUM = 0.40

# --- Colour -----------------------------------------------------------------------

#: CONVENTION. Distinct text colours: (lower bound, severity).
#: The only direct study found (Bhatia, Samal, Rajan & Kiviniemi 2011) tested 1, 4 and
#: 6 text colours with 180 undergraduates and found a penalty at 4 and 6 on subjective
#: "organisation" and "ease of use" only -- NO effect on task performance or time.
#: Two limits worth stating plainly: its ceiling was 6, so it says nothing about the
#: 7-17 range these bands actually operate in; and our bands are MORE PERMISSIVE than
#: its result. The impact string must not claim a performance cost.
TEXT_COLOUR_BANDS = ((17, "high"), (11, "medium"), (7, "low"))

#: CONVENTION. Distinct button treatments (bg, colour, border width, colour, radius).
#: No source exists. Searched; found nothing on how many button treatments a UI may
#: carry. Pure craft judgement. Unit: count of distinct fingerprints.
BUTTON_STYLE_BANDS = ((8, "high"), (5, "medium"), (3, "low"))

# --- Spacing and density ----------------------------------------------------------

#: CONVENTION. Body copy below this line-height ratio is tighter than the typographic
#: convention. It is NOT a proven readability failure and must not be reported as one.
#: Rello, Pielot & Marcos 2016 (n=104, eye-tracking) found NO significant effect of
#: line spacing on reading speed (F(3,89)=0.064, p=.978) anywhere across CSS 1.2-2.16.
#: They did find a comprehension penalty at their tightest condition -- CSS ~0.96 --
#: so the evidenced cliff is near 1.0, not 1.4. Their subjectively best-rated setting
#: was CSS ~1.68. 1.4 sits between: below the comfort convention, above the evidenced
#: failure point. Kept as a comfort signal at low severity. Unit: ratio of font-size.
TIGHT_LINE_HEIGHT = 1.4

#: Tags that can hold a block of body copy.
BODY_TAGS = ("P", "LI", "BLOCKQUOTE", "TD", "SPAN", "A", "DIV")

#: The MEASUREMENT WINDOW for body copy -- not a threshold, and deliberately not moved.
#: Raising the floor would hide exactly the small text the critical-print-size check
#: exists to catch, so that check uses its own eligibility (see ``_cps_eligible``).
BODY_MIN_TEXT_LEN = 20
BODY_FONT_SIZE_RANGE = (10.0, 22.0)

#: The tight-leading finding is pinned to this severity regardless of how widespread it
#: is. It used to escalate to high on share, which asserted a readability failure the
#: evidence does not support. Breadth is still reported as ``tight_share`` in evidence.
TIGHT_LINE_HEIGHT_SEVERITY = "low"

#: CONVENTION. Distinct padding tuples, as a proxy for spacing-scale sprawl. Four axes
#: multiply, so the bands are deliberately generous. The 4/8px grid the fix recommends
#: is itself convention (Material Design 2014; Bryn Jackson 2015) with a TECHNICAL
#: rationale -- 8 divides cleanly across 1x/1.5x/2x/3x display densities without
#: fractional pixels -- not a perceptual one. Nothing supports these band values.
PADDING_SCALE_BANDS = ((51, "high"), (31, "medium"), (16, "low"))

#: CONVENTION. (padT + padB) / fontSize below this is a VISUALLY DENSE control.
#: This is a density signal, not a target-size proxy: it measures vertical padding
#: relative to font size and says nothing about the control's actual dimensions.
#: The real target-size test is ``score_target_size`` (WCAG 2.5.8), which measures
#: absolute CSS px. Unit: dimensionless ratio.
CRAMPED_RATIO = 0.3
CRAMPED_SHARE_MEDIUM = 0.34

# --- Target size --------------------------------------------------------------------

#: SOURCED. WCAG 2.2 SC 2.5.8 Target Size (Minimum), Level AA -- 24x24 CSS px.
#: Level AA is the baseline required by the European Accessibility Act. Unit: CSS px.
TARGET_MIN_CSS_PX = 24.0

#: SOURCED. WCAG 2.2 SC 2.5.5 Target Size (Enhanced), Level AAA -- 44x44 CSS px.
#: This is the ENHANCED level, not the baseline. Unit: CSS px (~11.6 mm), which is not
#: the same size as Apple's 44 pt (~6.9 mm). Unit: CSS px.
TARGET_ENHANCED_CSS_PX = 44.0

#: SOURCED. The usability optimum, which is a different question from compliance.
#: Parhi, Karlson & Bederson 2006 (MobileHCI, n=20) recommend 9.2 mm for discrete taps
#: under one-handed thumb use; error rate stopped improving above 9.6 mm. 9.2 mm is
#: ~35 CSS px. Reported as context, never flagged against. Unit: CSS px.
TARGET_USABILITY_CSS_PX = 35.0

#: SOURCED. WCAG 2.5.8 spacing exception: an undersized target passes if a 24 CSS px
#: DIAMETER circle centred on its bounding box does not intersect another target, or
#: another undersized target's circle. Unit: CSS px (diameter).
TARGET_SPACING_CIRCLE_PX = 24.0

#: CONVENTION. Heuristic for WCAG 2.5.8's "inline" exception (a target within a
#: sentence, constrained by the line-height of surrounding text). We cannot see the
#: DOM's parentage from a flat element record, so we approximate: a text-bearing
#: anchor no taller than this multiple of its own font size is treated as inline.
#: Unit: multiple of font-size.
INLINE_TARGET_HEIGHT_RATIO = 1.6

#: CONVENTION. Share of measurable targets failing 2.5.8: (lower bound, severity).
TARGET_FAIL_BANDS = ((0.25, "high"), (0.10, "medium"))

#: Above this many targets on one page, the O(n^2) spacing-exception test is skipped
#: and said so in the evidence -- never silently.
TARGET_PAIRWISE_CAP = 2000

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
        "threshold_provenance": "CONVENTION",
        "threshold_note": (
            "No study establishes how many distinct font sizes is too many. The "
            "near-duplicate-pair signal is an argument about process, not perception."
        ),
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
        "threshold_provenance": "CONVENTION",
        "threshold_note": (
            "Bhatia et al. 2011 (n=180) found a subjective penalty at 4 and 6 text "
            "colours with no effect on task performance or time; its ceiling was 6, so "
            "it does not speak to the 7-17 range these bands use. Our bands are more "
            "permissive than that result."
        ),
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
                    "every additional colour is another value someone has to keep "
                    "above the contrast minimum by hand. The measured cost of a "
                    "crowded text palette is to how organised and easy-to-use a page "
                    "feels; it has not been shown to slow people down."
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
        "button_threshold_provenance": "CONVENTION",
        "button_threshold_note": (
            "No study establishes how many button treatments a UI may carry. These "
            "bands are craft judgement."
        ),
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
                severity=TIGHT_LINE_HEIGHT_SEVERITY,
                impact=(
                    "{} of {} measured body text blocks render below a {} line-height "
                    "ratio, which is tighter than the typographic convention for body "
                    "copy. Treat this as a comfort and consistency signal rather than "
                    "a readability failure: the controlled evidence finds no reading-"
                    "speed penalty across this range, and locates the point where "
                    "comprehension actually suffers nearer a ratio of 1.0."
                    .format(tight_count, eligible, TIGHT_LINE_HEIGHT)
                ),
                effort="low",
                fix=(
                    "If you want the conventional setting, put a base line-height of "
                    "1.5 on body copy (1.2-1.3 is for large headings only) and let it "
                    "inherit, rather than setting pixel line-heights per component. "
                    "The stronger reason to do it is consistency: inherited leading "
                    "stops each component inventing its own. Anything at or below a "
                    "ratio of 1.0 is worth fixing on its own merits."
                ),
                id="ui.spacing.lineheight",
                category="Spacing and density",
                evidence={
                    "tight_body_blocks": tight_count,
                    "body_blocks_measured": eligible,
                    "tight_share": round(share, 3),
                    "threshold_ratio": TIGHT_LINE_HEIGHT,
                    "threshold_provenance": "CONVENTION",
                    "line_height_normal_blocks": normal_count,
                    "note": (
                        "line-height:normal blocks are reported as context only, "
                        "never flagged"
                    ),
                    "evidence_note": (
                        "1.4 is a typographic convention, not a measured threshold. "
                        "Rello, Pielot & Marcos 2016 (CHI, n=104) found no significant "
                        "effect of line spacing on reading speed across CSS 1.2-2.16; "
                        "the comprehension penalty appeared only at CSS ~0.96."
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
                    "threshold_provenance": "CONVENTION",
                    "threshold_note": (
                        "The 4/8px grid is convention with a technical rationale "
                        "(clean division across 1x/1.5x/2x/3x display densities), not "
                        "a perceptual one. Nothing supports these band values."
                    ),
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
                    "size. Visually dense controls read as decoration rather than as "
                    "things you can press, and the label sits hard against the edge."
                    " This is a density measure only -- whether these controls are big "
                    "enough to hit is a separate, absolute question answered by the "
                    "target-size check (ui.target.size)."
                    .format(cramped_count, controls, CRAMPED_RATIO)
                ),
                effort="low",
                fix=(
                    "Give controls at least 0.5em vertical padding, set once on a "
                    "shared control class rather than per instance. For the minimum "
                    "hit area, see ui.target.size -- padding and target size are "
                    "different problems and a control can pass one while failing the "
                    "other."
                ),
                id="ui.spacing.cramped",
                category="Spacing and density",
                evidence={
                    "cramped_controls": cramped_count,
                    "controls_measured": controls,
                    "cramped_share": round(cramped_share, 3),
                    "ratio_threshold": CRAMPED_RATIO,
                    "threshold_provenance": "CONVENTION",
                    "measures": (
                        "vertical padding relative to font size -- a density signal, "
                        "not a target-size proxy"
                    ),
                    "examples": cramped_examples,
                },
                locations=_locations(cramped_where),
            )
        )

    return (findings, stats)



# ----------------------------------------------------------------- body text size

def _cps_eligible(el: Dict[str, Any], tag: str, font_size: float) -> bool:
    """Body-copy test for the critical-print-size check.

    Deliberately NOT ``BODY_FONT_SIZE_RANGE``. That window floors at 10px because it
    exists to isolate body-ish copy for the line-height check; reusing it here would
    hide 8px legal text, which is precisely the text this check exists to find. The
    4px floor is the same sanity bound the typography scorer uses.
    """
    return (
        tag in BODY_TAGS
        and (el.get("textLen") or 0) >= BODY_MIN_TEXT_LEN
        and 4.0 <= font_size <= BODY_FONT_SIZE_RANGE[1]
    )


def score_body_size(pages) -> Tuple[List[Finding], Dict[str, Any]]:
    """Body copy rendering below critical print size.

    Critical print size is the smallest text at which reading still runs at maximum
    speed -- a consensus 0.2 deg of visual angle, measured as x-height. Under it,
    reading slows. It is an optimisation finding, not an accessibility failure, and
    the severity is capped accordingly: 16px is the browser default, and calling the
    default a failure would be both wrong and useless.
    """
    measured = 0
    below = 0
    below_where: set = set()
    examples: List[Dict[str, Any]] = []
    sizes: Counter = Counter()

    for url, el in iter_elements(pages):
        tag = tag_of(el)
        font_size = float(el.get("fontSize") or 0)
        if not _cps_eligible(el, tag, font_size):
            continue
        measured += 1
        sizes[bucket_font_size(font_size)] += 1
        if font_size < BODY_MIN_CPS_PX:
            below += 1
            below_where.add(url)
            if len(examples) < 12:
                examples.append(
                    {
                        "tag": tag,
                        "cls": (el.get("cls") or "")[:60],
                        "fontSize": font_size,
                        "text": el.get("text", ""),
                        "url": url,
                    }
                )

    share = (below / measured) if measured else 0.0

    stats = {
        "body_blocks_sized": measured,
        "body_blocks_below_cps": below,
        "below_cps_share": round(share, 3),
        "cps_floor_css_px": BODY_MIN_CPS_PX,
        "unit": "CSS px",
        "assumed_viewing_distance": "CSS reference (~28in / 96dpi)",
        "threshold_provenance": "SOURCED (angle) + DERIVED (px conversion)",
        "derivation": (
            "{} deg x-height / {} deg per CSS px / {} x-height fraction = {} CSS px"
            .format(
                CRITICAL_PRINT_SIZE_DEG,
                CSS_PX_VISUAL_ANGLE_DEG,
                X_HEIGHT_FRACTION,
                BODY_MIN_CPS_PX,
            )
        ),
        "sizes_seen": [{"px": s, "elements": n} for s, n in sizes.most_common(10)],
    }

    if not below:
        return ([], stats)

    finding = Finding(
        severity="medium" if share >= CPS_SHARE_MEDIUM else "low",
        impact=(
            "{} of {} body text blocks render below {} CSS px, the size under which "
            "reading stops running at full speed. This is a reading-speed cost, not an "
            "accessibility failure -- 16px is the browser default and sits just under "
            "the line. It matters most for long-form copy and for older readers, and "
            "least for a label someone glances at once."
            .format(below, measured, BODY_MIN_CPS_PX)
        ),
        effort="low",
        fix=(
            "Raise long-form body copy to {} CSS px or above, set once on a base rule "
            "and inherited. Small print (captions, legal, metadata) can stay smaller by "
            "intent -- the point is to choose it rather than inherit it from a "
            "component that happened to be built at 13px."
            .format(BODY_MIN_CPS_PX)
        ),
        id="ui.type.bodysize",
        category="Typography",
        evidence=dict(stats, examples=examples),
        locations=_locations(below_where),
    )
    return ([finding], stats)


# ------------------------------------------------------------------- target size

def _is_pointer_target(el: Dict[str, Any]) -> bool:
    """Anything a pointer is meant to hit: controls, plus real links."""
    return bool(is_control(el) or (tag_of(el) == "A" and el.get("href")))


def _is_inline_target(el: Dict[str, Any]) -> bool:
    """Approximate WCAG 2.5.8's "inline" exception.

    The real criterion is a target in a sentence, or one whose size is constrained by
    the line-height of non-target text. A flat element record has no parentage, so we
    approximate: a text-bearing anchor no taller than a line box of its own font size
    is almost certainly sitting in running text. CONVENTION -- it is a heuristic, and
    it errs toward exempting, which under-reports rather than crying wolf.
    """
    if tag_of(el) != "A" or (el.get("textLen") or 0) <= 0:
        return False
    font_size = float(el.get("fontSize") or 0)
    height = float(el.get("h") or 0)
    if font_size <= 0 or height <= 0:
        return False
    return height <= font_size * INLINE_TARGET_HEIGHT_RATIO


def _rect(el: Dict[str, Any]) -> Tuple[float, float, float, float]:
    x = float(el.get("x") or 0.0)
    y = float(el.get("y") or 0.0)
    return (x, y, x + float(el.get("w") or 0.0), y + float(el.get("h") or 0.0))


def _circle_clears_rect(cx: float, cy: float, radius: float, rect) -> bool:
    """True when a circle at ``(cx, cy)`` does not intersect ``rect``."""
    x0, y0, x1, y1 = rect
    nx = min(max(cx, x0), x1)
    ny = min(max(cy, y0), y1)
    dx, dy = cx - nx, cy - ny
    return (dx * dx + dy * dy) >= (radius * radius)


def score_target_size(pages) -> Tuple[List[Finding], Dict[str, Any]]:
    """Tap targets too small or too tightly packed to hit reliably.

    This tool asks a visitor-facing question -- does this look and feel broken? -- so
    the finding is framed as a PITFALL: these targets are hard to hit, here is how
    small they actually are. It is not a conformance verdict, and it must not read as
    one. The accessibility tool may later own the same measurement as conformance
    ("does this pass SC 2.5.8"); same geometry, different question, no conflict.

    The measurement itself is WCAG 2.2 SC 2.5.8's, because it is the best-specified
    one available: a target passes at 24x24 CSS px, or via the spacing exception --
    a 24 CSS px *diameter* circle centred on its bounding box must not intersect
    another target, nor another undersized target's circle. The standards citation
    lives in the evidence, not in the headline.

    Two of the five exceptions cannot be detected from rendered geometry at all --
    "user agent control" and "essential" -- and "inline" is approximated. So a finding
    here narrows the list a human has to look at; it does not close it. That limit is
    stated in the finding itself, not buried in this docstring.
    """
    radius = TARGET_SPACING_CIRCLE_PX / 2.0

    evaluated = 0
    failing = 0
    exempt_inline = 0
    passed_by_spacing = 0
    unevaluated = 0
    unevaluated_reasons: Counter = Counter()
    fail_where: set = set()
    examples: List[Dict[str, Any]] = []
    smallest_seen: List[float] = []

    for page in pages or []:
        url = page.get("url", "")
        elements = page.get("elements") or []
        targets = [el for el in elements if _is_pointer_target(el)]
        if not targets:
            continue

        # Geometry we cannot trust -- an older crawl with no x -- is reported as
        # unevaluated rather than guessed at in either direction.
        geometry_ok = all("x" in el and "y" in el for el in targets)
        too_many = len(targets) > TARGET_PAIRWISE_CAP

        rects = [_rect(el) for el in targets]
        undersized = set()
        for i, el in enumerate(targets):
            if (
                float(el.get("w") or 0) < TARGET_MIN_CSS_PX
                or float(el.get("h") or 0) < TARGET_MIN_CSS_PX
            ):
                undersized.add(i)

        for i, el in enumerate(targets):
            if i not in undersized:
                evaluated += 1
                continue

            if _is_inline_target(el):
                exempt_inline += 1
                continue

            if not geometry_ok or too_many:
                unevaluated += 1
                unevaluated_reasons[
                    "no element geometry" if not geometry_ok
                    else "over the pairwise cap"
                ] += 1
                continue

            evaluated += 1
            x0, y0, x1, y1 = rects[i]
            cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0

            clear = True
            for j in range(len(targets)):
                if j == i:
                    continue
                if j in undersized:
                    jx0, jy0, jx1, jy1 = rects[j]
                    jcx, jcy = (jx0 + jx1) / 2.0, (jy0 + jy1) / 2.0
                    dx, dy = cx - jcx, cy - jcy
                    if (dx * dx + dy * dy) < (TARGET_SPACING_CIRCLE_PX ** 2):
                        clear = False
                        break
                elif not _circle_clears_rect(cx, cy, radius, rects[j]):
                    clear = False
                    break

            if clear:
                passed_by_spacing += 1
                continue

            failing += 1
            fail_where.add(url)
            # The smallest offender is what gives the finding its bite: a reader
            # argues with "too small", not with "these are 20px, the floor is 24".
            smallest_seen.append(
                min(float(el.get("w") or 0), float(el.get("h") or 0))
            )
            if len(examples) < 12:
                examples.append(
                    {
                        "tag": tag_of(el),
                        "cls": (el.get("cls") or "")[:60],
                        "text": (el.get("text") or el.get("ariaLabel") or "")[:40],
                        "w": el.get("w"),
                        "h": el.get("h"),
                        "url": url,
                    }
                )

    share = (failing / evaluated) if evaluated else 0.0

    smallest = min(smallest_seen) if smallest_seen else 0.0

    stats = {
        "targets_evaluated": evaluated,
        "targets_sub_minimum": failing,
        "smallest_target_css_px": round(smallest, 1),
        "failing_share": round(share, 3),
        "exempt_inline": exempt_inline,
        "passed_by_spacing_exception": passed_by_spacing,
        "targets_unevaluated": unevaluated,
        "unevaluated_reasons": dict(unevaluated_reasons),
        "minimum_css_px": TARGET_MIN_CSS_PX,
        "enhanced_css_px": TARGET_ENHANCED_CSS_PX,
        "usability_reference_css_px": TARGET_USABILITY_CSS_PX,
        "unit": "CSS px",
        "threshold_provenance": "SOURCED (WCAG 2.2 SC 2.5.8, Level AA)",
        "standard": (
            "Measured against WCAG 2.2 SC 2.5.8 Target Size (Minimum), Level AA -- "
            "24x24 CSS px, or the 24 CSS px spacing exception. 44x44 CSS px is Level "
            "AAA (SC 2.5.5). Reported here as a usability pitfall, not as a "
            "conformance verdict; conformance is the accessibility tool's question."
        ),
        "undetectable_exceptions": ["user agent control", "essential"],
    }

    if not failing:
        return ([], stats)

    finding = Finding(
        severity=_band(share, TARGET_FAIL_BANDS) or "low",
        impact=(
            "{} of {} tap targets are too small to hit reliably: the smallest measures "
            "{:.0f} CSS px on its shortest side, against a {:.0f} px floor, and they "
            "are packed too closely together to make up for it. Targets this size get "
            "missed and mis-hit -- users tap the wrong item, tap twice, or give up on "
            "the control. It is worst one-handed, on a phone, in motion, and for anyone "
            "whose hands are less than steady, which on a long enough timeline is "
            "everyone. The cost shows up as an interface that feels fiddly and badly "
            "made rather than as an error anyone reports."
            .format(failing, evaluated, smallest, TARGET_MIN_CSS_PX)
        ),
        effort="medium",
        fix=(
            "Bring these targets to at least {:.0f}x{:.0f} CSS px, or leave enough "
            "clear space around each that a {:.0f} CSS px circle centred on it touches "
            "nothing else. Padding counts -- the target is the clickable box, not the "
            "ink -- so this is usually a few lines of CSS on a shared control class, "
            "not a redesign. For touch specifically the measured comfortable size is "
            "nearer {:.0f} CSS px (~9.2mm). Mind the unit: these are CSS px, and "
            "Apple's 44 pt is a different, smaller measure. The {:.0f} px floor and the "
            "spacing rule are WCAG 2.2 SC 2.5.8 Level AA; see the evidence below."
            .format(
                TARGET_MIN_CSS_PX,
                TARGET_MIN_CSS_PX,
                TARGET_SPACING_CIRCLE_PX,
                TARGET_USABILITY_CSS_PX,
                TARGET_MIN_CSS_PX,
            )
        ),
        id="ui.target.size",
        category="Tap targets",
        evidence=dict(
            stats,
            examples=examples,
            caveat=(
                "The user-agent-control and essential exceptions cannot be detected "
                "from rendered geometry, and inline is approximated by height relative "
                "to font size. Confirm each hit before filing it."
            ),
        ),
        locations=_locations(fail_where),
    )
    return ([finding], stats)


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
    body_findings, body_stats = score_body_size(pages)
    target_findings, target_stats = score_target_size(pages)
    consistency_findings, consistency_stats = score_consistency(pages)

    findings = sort_findings(
        type_findings
        + colour_findings
        + spacing_findings
        + body_findings
        + target_findings
        + consistency_findings
    )

    font_sizes = type_stats["distinct_font_sizes"]
    button_styles = colour_stats["distinct_button_styles"]
    text_colours = colour_stats["distinct_text_colours"]
    small_text = body_stats["body_blocks_below_cps"]
    text_blocks = body_stats["body_blocks_sized"]
    small_targets = target_stats["targets_sub_minimum"]

    # Facts first. Every segment is a count a reader can verify by looking at the page,
    # which is the point: a number you can check invites a fix, an absolute score
    # invites an argument about the scoring.
    money_line = (
        "{} font sizes · {} button styles · {} text colours · "
        "{} of {} text blocks below the readability floor · "
        "{} sub-minimum tap targets".format(
            font_sizes,
            button_styles,
            text_colours,
            small_text,
            text_blocks,
            small_targets,
        )
    )

    summary = {
        "pages": len(pages),
        "elements": sum(len(p.get("elements") or []) for p in pages),
        "font_sizes": font_sizes,
        "button_styles": button_styles,
        "text_colours": text_colours,
        "small_text_blocks": small_text,
        "text_blocks_measured": text_blocks,
        "sub_minimum_targets": small_targets,
        "money_line": money_line,
        "health_score": health_score(findings),
        "findings": len(findings),
        "typography": type_stats,
        "colour": colour_stats,
        "spacing": spacing_stats,
        "body_size": body_stats,
        "target_size": target_stats,
        "consistency": consistency_stats,
    }
    return (findings, summary)
