"""Browser-free selftest.

    The styling of one card is UI; 300 cards with no pagination is UX.

Builds a synthetic two-page corpus in the exact shape ``crawl.crawl()`` returns, runs
the real ``analyze`` / ``build_census`` / ``write_report`` code over it, and asserts the
contract holds. No Playwright, no Chromium, no network:

    python tests/selftest.py

The corpus is deliberately a bad site -- sprawling type and colour, six button
treatments, tight leading, a ``card`` component restyled five ways, star reviews, a
search box, and a login page -- so every check has something to find.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ui_audit.census import build_census  # noqa: E402
from ui_audit.extract import element  # noqa: E402
from ui_audit.manners import allows, parse_robots  # noqa: E402
from ui_audit.report import render_html, write_report  # noqa: E402
from ui_audit.schema import (  # noqa: E402
    CONTRACT_FIELDS,
    EFFORTS,
    SEVERITIES,
    Finding,
    SchemaError,
    validate_contract,
)
from ui_audit.score import analyze  # noqa: E402

HOME = "https://example.test/"
LOGIN = "https://example.test/login"

PASSED = []
FAILED = []


def check(label: str, condition: bool, detail: str = "") -> None:
    if condition:
        PASSED.append(label)
        print("  PASS  {}".format(label))
    else:
        FAILED.append(label)
        print("  FAIL  {}  {}".format(label, detail))


# ------------------------------------------------------------------ the fixtures

#: 16 distinct rendered sizes, including near-duplicate pairs (15/16, 17/18).
LADDER = [48, 44, 36, 32, 28, 24, 22, 20, 18, 17, 16, 15, 14, 13, 12, 11]

#: 12 distinct text colours -- mostly near-identical greys, which is the real smell.
PALETTE = [
    "rgb(17, 24, 39)", "rgb(31, 41, 55)", "rgb(55, 65, 81)", "rgb(75, 85, 99)",
    "rgb(107, 114, 128)", "rgb(156, 163, 175)", "rgb(37, 99, 235)", "rgb(29, 78, 216)",
    "rgb(220, 38, 38)", "rgb(5, 150, 105)", "rgb(120, 53, 15)", "rgb(88, 28, 135)",
]

#: Six button treatments that share nothing.
BUTTON_STYLES = [
    {"bg": "rgb(37, 99, 235)", "color": "rgb(255, 255, 255)", "borderRadius": 6.0,
     "borderWidth": 0.0, "borderColor": "rgba(0, 0, 0, 0)"},
    {"bg": "rgb(29, 78, 216)", "color": "rgb(255, 255, 255)", "borderRadius": 999.0,
     "borderWidth": 0.0, "borderColor": "rgba(0, 0, 0, 0)"},
    {"bg": "rgba(0, 0, 0, 0)", "color": "rgb(37, 99, 235)", "borderRadius": 0.0,
     "borderWidth": 1.0, "borderColor": "rgb(37, 99, 235)"},
    {"bg": "rgb(220, 38, 38)", "color": "rgb(255, 255, 255)", "borderRadius": 2.0,
     "borderWidth": 0.0, "borderColor": "rgba(0, 0, 0, 0)"},
    {"bg": "rgb(17, 24, 39)", "color": "rgb(250, 204, 21)", "borderRadius": 12.0,
     "borderWidth": 2.0, "borderColor": "rgb(250, 204, 21)"},
    {"bg": "rgb(229, 231, 235)", "color": "rgb(55, 65, 81)", "borderRadius": 4.0,
     "borderWidth": 1.0, "borderColor": "rgb(156, 163, 175)"},
]

#: Five treatments of one .card component -- the no-shared-component-layer symptom.
CARD_STYLES = [
    {"bg": "rgb(255, 255, 255)", "borderRadius": 8.0, "borderWidth": 1.0,
     "borderColor": "rgb(229, 231, 235)", "fontWeight": "400"},
    {"bg": "rgb(249, 250, 251)", "borderRadius": 0.0, "borderWidth": 0.0,
     "borderColor": "rgba(0, 0, 0, 0)", "fontWeight": "500"},
    {"bg": "rgb(255, 255, 255)", "borderRadius": 16.0, "borderWidth": 2.0,
     "borderColor": "rgb(37, 99, 235)", "fontWeight": "700"},
    {"bg": "rgb(17, 24, 39)", "borderRadius": 4.0, "borderWidth": 0.0,
     "borderColor": "rgba(0, 0, 0, 0)", "fontWeight": "600"},
    {"bg": "rgb(254, 249, 195)", "borderRadius": 24.0, "borderWidth": 1.0,
     "borderColor": "rgb(250, 204, 21)", "fontWeight": "300"},
]


def chrome(page_url: str) -> list:
    """Header, nav and footer -- present on every page, so the census calls them global."""
    return [
        element(tag="HEADER", w=1366, h=72, childEls=3),
        element(tag="NAV", w=1366, h=48, childEls=5, cls="site-nav"),
        element(tag="A", cls="site-nav__link", fontSize=14, color=PALETTE[2],
                lineHeight="1.5", href=1, text="Home"),
        element(tag="A", cls="site-nav__link", fontSize=14, color=PALETTE[2],
                lineHeight="1.5", href=1, text="Products"),
        element(tag="FOOTER", w=1366, h=200, childEls=4, padT=32, padB=32,
                padL=24, padR=24),
        element(tag="P", cls="footer-note", fontSize=12, color=PALETTE[5],
                lineHeight="1.5", text="Copyright 2026 Example Test Limited, all rights."),
    ]


def home_page() -> dict:
    els = chrome(HOME)

    # A type ladder with no scale behind it: 16 sizes, 12 colours.
    for index, size in enumerate(LADDER):
        tag = "H2" if size > 24 else "P"
        els.append(
            element(
                tag=tag,
                cls="lede" if tag == "P" else "section-title",
                fontSize=float(size),
                color=PALETTE[index % len(PALETTE)],
                lineHeight="1.5",
                fontWeight="700" if tag == "H2" else "400",
                padT=8, padB=8,
                text="Everything you need to know about our range of things",
            )
        )

    # Body copy set far too tight.
    for i in range(6):
        els.append(
            element(
                tag="P",
                cls="body-copy",
                fontSize=16.0,
                lineHeight="18px",
                color=PALETTE[i % 3],
                padT=4, padB=4,
                text="This paragraph is set with cramped leading which makes it hard "
                     "to read across long lines number {}.".format(i),
            )
        )

    # Six button treatments, two of them cramped.
    for index, style in enumerate(BUTTON_STYLES):
        cramped = index >= 4
        els.append(
            element(
                tag="BUTTON",
                cls="btn btn--{}".format(index),
                fontSize=16.0,
                lineHeight="1.2",
                padT=2.0 if cramped else 12.0,
                padB=2.0 if cramped else 12.0,
                padL=16.0, padR=16.0,
                w=140, h=20 if cramped else 44,
                childEls=0,
                text="Buy now",
                **style,
            )
        )

    # One .card component, five different treatments.
    for index in range(10):
        style = CARD_STYLES[index % len(CARD_STYLES)]
        els.append(
            element(
                tag="DIV",
                cls="card product-card",
                fontSize=16.0,
                lineHeight="1.5",
                color=PALETTE[index % len(PALETTE)],
                padT=16.0, padB=16.0, padL=16.0, padR=16.0,
                w=300, h=220,
                childEls=3,
                **style,
            )
        )
        els.append(
            element(
                tag="H3",
                cls="card__title",
                fontSize=20.0,
                lineHeight="1.3",
                color=PALETTE[index % len(PALETTE)],
                fontWeight="700",
                text="Product number {}".format(index),
            )
        )

    # Star ratings, with no semantic markup at all.
    for i in range(4):
        els.append(
            element(
                tag="SPAN",
                cls="review-stars",
                fontSize=14.0,
                lineHeight="1.4",
                color="rgb(250, 204, 21)",
                text="★★★★☆ 4.0 from reviewers",
            )
        )

    # Search.
    els.append(
        element(
            tag="INPUT",
            type="search",
            cls="search-field",
            placeholder="Search products",
            fontSize=16.0,
            padT=10.0, padB=10.0, padL=12.0, padR=12.0,
            w=280, h=40,
        )
    )

    return {"url": HOME, "title": "Example Test - Home", "elements": els}


def login_page() -> dict:
    els = chrome(LOGIN)
    els.extend(
        [
            element(tag="H1", cls="auth-title", fontSize=32.0, lineHeight="1.2",
                    fontWeight="700", color=PALETTE[0], text="Sign in to your account"),
            element(tag="LABEL", cls="field__label", fontSize=13.0, lineHeight="1.5",
                    color=PALETTE[3], text="Email address"),
            element(tag="INPUT", type="email", cls="field__input", fontSize=16.0,
                    padT=10.0, padB=10.0, padL=12.0, padR=12.0, w=320, h=42),
            element(tag="LABEL", cls="field__label", fontSize=13.0, lineHeight="1.5",
                    color=PALETTE[3], text="Password"),
            element(tag="INPUT", type="password", cls="field__input", fontSize=16.0,
                    padT=10.0, padB=10.0, padL=12.0, padR=12.0, w=320, h=42),
            element(tag="BUTTON", type="submit", cls="btn btn--0", fontSize=16.0,
                    lineHeight="1.2", padT=12.0, padB=12.0, padL=16.0, padR=16.0,
                    w=320, h=44, text="Sign in", **BUTTON_STYLES[0]),
            element(tag="A", cls="text-link", fontSize=14.0, lineHeight="1.5",
                    color=PALETTE[6], href=1, text="Forgot your password?"),
            element(tag="P", cls="body-copy", fontSize=15.0, lineHeight="16px",
                    color=PALETTE[4],
                    text="By signing in you agree to the terms and the privacy policy."),
        ]
    )
    return {"url": LOGIN, "title": "Example Test - Sign in", "elements": els}


def normal_line_height_corpus() -> list:
    """A page whose body copy is entirely ``line-height: normal``.

    It resolves to about 1.2, which is under the tight threshold -- but it is also the
    browser default, so it must be reported as context and never hard-flagged.
    """
    return [
        {
            "url": "https://plain.test/",
            "title": "Plain",
            "elements": [
                element(tag="P", fontSize=16.0, lineHeight="normal", color=PALETTE[0],
                        text="An entirely unstyled paragraph of default body copy here.")
                for _ in range(20)
            ],
        }
    ]


def body_size_corpus(size: float, count: int = 10) -> list:
    """A page whose body copy is entirely at ``size`` CSS px."""
    return [
        {
            "url": "https://type.test/",
            "title": "Type",
            "elements": [
                element(tag="P", fontSize=size, lineHeight="1.5", color=PALETTE[0],
                        text="A paragraph of ordinary body copy, long enough to count.")
                for _ in range(count)
            ],
        }
    ]


def target_size_corpus() -> list:
    """Geometry that exercises every branch of the WCAG 2.5.8 check.

    Laid out with real coordinates, because the spacing exception is a 2-D test and a
    fixture stacked at the origin can only ever prove the failing branch:

      big        44x44 at (200, 0)   -- passes on size alone
      iso        20x20 at (0, 0)     -- undersized but isolated: passes on SPACING
      packed-a   20x20 at (0, 200)   -- undersized, 22px from its neighbour: FAILS
      packed-b   20x20 at (22, 200)  -- ditto
      link       80x20 at (0, 400)   -- undersized but inline: exempt
    """
    return [
        {
            "url": "https://targets.test/",
            "title": "Targets",
            "elements": [
                element(tag="BUTTON", cls="big", fontSize=16.0, w=44, h=44,
                        x=200, y=0, text="Big"),
                element(tag="BUTTON", cls="iso", fontSize=16.0, w=20, h=20,
                        x=0, y=0, text="Iso"),
                element(tag="BUTTON", cls="packed-a", fontSize=16.0, w=20, h=20,
                        x=0, y=200, text="A"),
                element(tag="BUTTON", cls="packed-b", fontSize=16.0, w=20, h=20,
                        x=22, y=200, text="B"),
                element(tag="A", cls="inline-link", fontSize=14.0, href=1,
                        w=80, h=20, x=0, y=400, text="a link inside a sentence"),
            ],
        }
    ]


def roomy_target_corpus() -> list:
    """Every target comfortably over 24x24 and well separated -- must not fire."""
    return [
        {
            "url": "https://roomy.test/",
            "title": "Roomy",
            "elements": [
                element(tag="BUTTON", cls="btn-{}".format(i), fontSize=16.0,
                        w=48, h=48, x=i * 120, y=0, text="Action {}".format(i))
                for i in range(4)
            ],
        }
    ]


# ---------------------------------------------------------------------- the checks

def main() -> int:
    pages = [home_page(), login_page()]

    print("ui_audit selftest -- synthetic corpus, no browser")
    print("")
    print("Corpus: {} pages, {} elements".format(
        len(pages), sum(len(p["elements"]) for p in pages)))
    print("")

    findings, summary = analyze(pages)
    census = build_census(pages)

    print("Money line: {}".format(summary["money_line"]))
    print("Health score: {}/100".format(summary["health_score"]))
    print("Findings: {}".format(", ".join(f.id for f in findings) or "none"))
    print("")

    print("Schema contract")
    ok = True
    for finding in findings:
        try:
            validate_contract(finding.to_dict(), where=finding.id)
        except SchemaError as exc:
            ok = False
            print("        {}".format(exc))
    check("every finding validates against the four-field contract", ok)
    check(
        "severity values are in the controlled vocabulary",
        all(f.severity in SEVERITIES for f in findings),
    )
    check(
        "effort values are in the controlled vocabulary",
        all(f.effort in EFFORTS for f in findings),
    )
    check(
        "impact and fix are non-empty prose",
        all(f.impact.strip() and f.fix.strip() for f in findings),
    )

    bad_severity = False
    try:
        Finding(severity="blocker", impact="x", effort="low", fix="y")
    except SchemaError:
        bad_severity = True
    check("an out-of-vocabulary severity raises on construction", bad_severity)

    bad_effort = False
    try:
        Finding(severity="high", impact="x", effort="enormous", fix="y")
    except SchemaError:
        bad_effort = True
    check("an out-of-vocabulary effort raises on construction", bad_effort)

    print("")
    print("Checks fire")
    ids = {f.id for f in findings}
    for required in ("ui.type.scale", "ui.colour.buttons", "ui.consistency.component"):
        check("{} fires".format(required), required in ids, sorted(ids))

    check(
        "typography counted at least 15 distinct sizes",
        summary["font_sizes"] >= 15,
        summary["font_sizes"],
    )
    check(
        "near-duplicate font sizes were detected",
        bool(summary["typography"]["near_duplicate_pairs"]),
    )
    check(
        "at least 6 button treatments were fingerprinted",
        summary["button_styles"] >= 6,
        summary["button_styles"],
    )
    check(
        "tight body leading was flagged",
        "ui.spacing.lineheight" in ids,
        sorted(ids),
    )
    check(
        "cramped controls were flagged",
        "ui.spacing.cramped" in ids,
        sorted(ids),
    )

    drift = [f for f in findings if f.id == "ui.consistency.component"]
    check(
        "the drifting .card component is named in the evidence",
        bool(drift)
        and any(
            c["token"] == "card" for c in drift[0].evidence.get("components", [])
        ),
    )

    money_ok = re.match(
        r"^\d+ font sizes · \d+ button styles · \d+ text colours · "
        r"\d+ of \d+ text blocks below the readability floor · "
        r"\d+ sub-minimum tap targets$",
        summary["money_line"],
    )
    check("money line has the agreed shape", bool(money_ok), summary["money_line"])
    check(
        "the money line leads with counts, not a score",
        "health" not in summary["money_line"].lower()
        and "/100" not in summary["money_line"],
        summary["money_line"],
    )

    print("")
    print("line-height: normal is context, not a finding")
    plain_findings, plain_summary = analyze(normal_line_height_corpus())
    plain_ids = {f.id for f in plain_findings}
    check(
        "an all-normal page is not flagged for tight leading",
        "ui.spacing.lineheight" not in plain_ids,
        sorted(plain_ids),
    )
    check(
        "normal blocks are still counted as context",
        plain_summary["spacing"]["line_height_normal_blocks"] == 20,
        plain_summary["spacing"]["line_height_normal_blocks"],
    )

    print("")
    print("Body text size vs critical print size")
    from ui_audit.score import BODY_MIN_CPS_PX  # noqa: E402

    check(
        "the CPS floor derives to 18 CSS px",
        BODY_MIN_CPS_PX == 18,
        BODY_MIN_CPS_PX,
    )
    small_findings, small_summary = analyze(body_size_corpus(14.0))
    small_ids = {f.id for f in small_findings}
    check("body copy at 14px is flagged", "ui.type.bodysize" in small_ids, sorted(small_ids))
    check(
        "every 14px block is counted as below CPS",
        small_summary["body_size"]["body_blocks_below_cps"] == 10,
        small_summary["body_size"],
    )
    big_findings, _ = analyze(body_size_corpus(18.0))
    check(
        "body copy at 18px is not flagged",
        "ui.type.bodysize" not in {f.id for f in big_findings},
        sorted(f.id for f in big_findings),
    )
    # The line-height window floors at 10px. If the CPS check reused it, 8px legal
    # print -- the worst case -- would be invisible. It must not be.
    tiny_findings, tiny_summary = analyze(body_size_corpus(8.0))
    check(
        "8px copy is caught, not hidden by the 10px measurement window",
        "ui.type.bodysize" in {f.id for f in tiny_findings}
        and tiny_summary["body_size"]["body_blocks_below_cps"] == 10,
        tiny_summary["body_size"],
    )
    check(
        "the body-size finding never escalates past medium",
        all(
            f.severity in ("low", "medium")
            for f in list(small_findings) + list(tiny_findings)
            if f.id == "ui.type.bodysize"
        ),
    )

    print("")
    print("Target size (WCAG 2.2 SC 2.5.8)")
    tgt_findings, tgt_summary = analyze(target_size_corpus())
    tgt = tgt_summary["target_size"]
    check("undersized targets are flagged", "ui.target.size" in {f.id for f in tgt_findings})
    check(
        "the two packed 20x20 targets fail",
        tgt["targets_sub_minimum"] == 2,
        tgt,
    )
    check(
        "the isolated 20x20 target passes on the spacing exception",
        tgt["passed_by_spacing_exception"] == 1,
        tgt,
    )
    check(
        "the inline link is exempted, not failed",
        tgt["exempt_inline"] == 1,
        tgt,
    )
    check(
        "nothing was left unevaluated when geometry is present",
        tgt["targets_unevaluated"] == 0,
        tgt,
    )
    check(
        "the finding states CSS px as its unit",
        any("CSS px" in f.fix and "CSS px" in f.impact
            for f in tgt_findings if f.id == "ui.target.size"),
    )

    tgt_finding = next(f for f in tgt_findings if f.id == "ui.target.size")
    # Pitfall framing, not a conformance verdict: the standard is the ruler, not the
    # headline. It belongs in evidence, where someone checking our work will look.
    check(
        "the headline reads as a usability pitfall, not a standards citation",
        not any(
            token in tgt_finding.impact
            for token in ("2.5.8", "WCAG", "Level AA", "conformance",
                          "European Accessibility Act")
        ),
        tgt_finding.impact[:120],
    )
    check(
        "the category is visitor-facing language",
        tgt_finding.category == "Tap targets",
        tgt_finding.category,
    )
    check(
        "the standard is still cited, in the evidence",
        "2.5.8" in str(tgt_finding.evidence.get("standard", "")),
    )
    # The bite is the comparison, so both halves of it must survive: what these
    # actually measure, and what the floor is.
    check(
        "the headline carries the measured size and the floor",
        "20 CSS px" in tgt_finding.impact and "24 px floor" in tgt_finding.impact,
        tgt_finding.impact[:200],
    )
    check(
        "the smallest offender is recorded",
        tgt["smallest_target_css_px"] == 20.0,
        tgt["smallest_target_css_px"],
    )
    check(
        "the finding admits the exceptions it cannot detect",
        any("essential" in str(f.evidence.get("caveat", "")).lower()
            for f in tgt_findings if f.id == "ui.target.size"),
    )
    roomy_findings, _ = analyze(roomy_target_corpus())
    check(
        "well-sized, well-spaced targets are not flagged",
        "ui.target.size" not in {f.id for f in roomy_findings},
        sorted(f.id for f in roomy_findings),
    )

    # The exception is a real geometric test, so pin its boundary: two undersized
    # targets pass when their centres are exactly one circle-diameter apart, and fail
    # one pixel closer. Without this, the check could "pass" by never applying.
    def packed_failures(centre_gap: int) -> int:
        corpus = target_size_corpus()
        for el in corpus[0]["elements"]:
            if el["cls"] == "packed-b":
                el["x"] = centre_gap
        return analyze(corpus)[1]["target_size"]["targets_sub_minimum"]

    check("centres exactly 24px apart clear the spacing exception",
          packed_failures(24) == 0, packed_failures(24))
    check("centres 23px apart do not", packed_failures(23) == 2, packed_failures(23))

    def iso_beside_big() -> dict:
        corpus = target_size_corpus()
        for el in corpus[0]["elements"]:
            if el["cls"] == "iso":
                el["x"] = 185  # circle now overlaps big's box
        return analyze(corpus)[1]["target_size"]
    check(
        "an undersized target crowding a sized one loses the exception",
        iso_beside_big()["passed_by_spacing_exception"] == 0,
        iso_beside_big(),
    )

    print("")
    print("Provenance discipline")
    lineheight = [f for f in findings if f.id == "ui.spacing.lineheight"]
    check(
        "tight leading is capped at low severity",
        bool(lineheight) and lineheight[0].severity == "low",
        [f.severity for f in lineheight],
    )
    check(
        "the line-height finding no longer claims a readability failure",
        bool(lineheight)
        and "most common reason" not in lineheight[0].impact.lower(),
    )
    check(
        "no finding cites the withdrawn MIT Touch Lab finger-size claim",
        not any(
            phrase in (f.impact + f.fix + str(f.evidence)).lower()
            for f in findings
            for phrase in ("touch lab", "dandekar")
        ),
    )
    check(
        "the cramped-controls fix no longer prescribes a target height",
        not any(
            "44px minimum target height" in f.fix
            for f in findings
            if f.id == "ui.spacing.cramped"
        ),
    )
    check(
        "convention-based checks declare themselves in evidence",
        summary["typography"]["threshold_provenance"] == "CONVENTION"
        and summary["colour"]["threshold_provenance"] == "CONVENTION",
    )
    check(
        "the sourced target-size check declares its standard",
        "2.5.8" in tgt["threshold_provenance"],
        tgt["threshold_provenance"],
    )

    print("")
    print("Census")
    purposes = {row["purpose"] for row in census}
    for required in ("Login / Auth", "Search", "Testimonials / Ratings"):
        check("census contains {}".format(required), required in purposes, sorted(purposes))
    check("census found the card grid", "Card grid" in purposes, sorted(purposes))
    check(
        "site chrome is scoped global",
        any(r["purpose"] == "Navigation" and r["scope"] == "global" for r in census),
        [(r["purpose"], r["scope"]) for r in census],
    )
    check(
        "the login form is scoped local",
        any(r["purpose"] == "Login / Auth" and r["scope"] == "local" for r in census),
    )
    check("every census row carries an instance count", all(r["instances"] > 0 for r in census))

    print("")
    print("UI/UX boundary")
    check(
        "every finding is namespaced ui.*",
        all(f.id.startswith("ui.") for f in findings),
        sorted(ids),
    )
    check(
        "no finding claims a relational problem",
        not any(
            word in (f.impact + f.fix).lower()
            for f in findings
            for word in ("pagination", "information architecture", "user journey")
        ),
    )

    print("")
    print("Report")
    out_dir = tempfile.mkdtemp(prefix="ui_audit_selftest_")
    try:
        paths = write_report(HOME, findings, summary, census, out_dir=out_dir)
        check("findings.json was written", os.path.isfile(paths["json"]))
        check("report.html was written", os.path.isfile(paths["html"]))

        with open(paths["json"], encoding="utf-8") as fh:
            payload = json.load(fh)
        check("findings.json is valid JSON with a findings list",
              isinstance(payload.get("findings"), list))
        check("payload declares the ui tool", payload.get("tool") == "ui")
        check(
            "0-100 health score in the payload",
            isinstance(payload.get("health_score"), int)
            and 0 <= payload["health_score"] <= 100,
            payload.get("health_score"),
        )

        contract_ok = True
        for entry in payload["findings"]:
            try:
                validate_contract(entry, where=entry.get("id", "?"))
            except SchemaError as exc:
                contract_ok = False
                print("        {}".format(exc))
        check("every serialised finding validates the contract", contract_ok)
        check(
            "the contract fields survive serialisation",
            all(all(k in e for k in CONTRACT_FIELDS) for e in payload["findings"]),
        )
        check("census is carried in the payload", len(payload.get("census", [])) == len(census))

        with open(paths["html"], encoding="utf-8") as fh:
            doc = fh.read()
        check("report.html is self-contained (no external fetches)",
              "http://" not in doc.replace(HOME, "").replace(LOGIN, "")
              and "<link " not in doc)
        check("report.html carries the money line", summary["money_line"] in doc)
        check("report.html carries the census table", "Component census" in doc)
        check("report.html is print-styled for A4", "@page" in doc and "A4" in doc)
        check(
            "PDF is optional and never fatal",
            paths["pdf"] is None or os.path.isfile(paths["pdf"]),
            paths["pdf_error"],
        )
        if paths["pdf"]:
            print("        (WeasyPrint present, PDF written)")
        else:
            print("        (WeasyPrint absent: {})".format(paths["pdf_error"][:80]))

        empty_html = render_html("https://clean.test/", [], {"money_line": "0 font sizes"}, [])
        check("a clean site renders without findings", "No UI findings" in empty_html)
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)

    print("")
    print("robots.txt rules")
    site = "https://example.test"
    star = "User-agent: other\nDisallow: /\n\nUser-agent: *\nDisallow: /private/  # staff\n"
    check("the * group applies", not allows(parse_robots(star), site + "/private/a"))
    check("another agent's group does not", allows(parse_robots(star), site + "/about"))
    check("our own group replaces *",
          allows(parse_robots(star + "User-agent: ui_audit\nDisallow: /x\n"), site + "/private/a"))
    rules = parse_robots("User-agent: *\nDisallow: /a\nAllow: /a/ok\nDisallow: /*.pdf$\nDisallow: /t\nAllow: /t\nDisallow:\n")
    check("the longest rule wins",
          allows(rules, site + "/a/ok/1") and not allows(rules, site + "/a/no"))
    check("Allow wins a tie", allows(rules, site + "/t"))
    check("* and $ are understood",
          not allows(rules, site + "/d/x.pdf") and allows(rules, site + "/d/x.pdf?v=1"))
    check("an empty Disallow allows everything",
          allows(parse_robots("User-agent: *\nDisallow:\n"), site + "/any"))

    print("")
    print("-" * 60)
    print("{} passed, {} failed".format(len(PASSED), len(FAILED)))
    if FAILED:
        for label in FAILED:
            print("  FAILED: {}".format(label))
        return 1
    print("selftest OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
