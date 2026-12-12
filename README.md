# UI-TOOL

A standalone **UI audit** for any website. It crawls the site, measures the computed
style of every visible element, and reports on whether the interface *looks right*:
the type scale, the colour palette, the spacing, whether text is big enough to read
comfortably, whether controls are big enough to hit, and whether one component renders
one way or five.

It is one of four independent site-audit tools (SEO, accessibility, UI, UX). Each has
its own crawler, its own extraction and its own report. They are a suite only in that
they share an output schema and a clean UI/UX boundary.

---

## The UI/UX boundary

UI is **static and per-element**: does this thing look right?
UX is **relational**: does this thing make sense next to those things?

> The styling of one card is UI; 300 cards with no pagination is UX.

So this tool deliberately says nothing about unbounded lists and pagination, competing
calls to action, form friction, duplicated navigation, or information architecture and
taxonomy. Those are the UX tool's findings, and duplicating them here would give two
tools two half-answers instead of one whole one.

The component census stays on the UI side because it is a *static count* -- what
components exist and how often -- not a judgement about flow.

---

## Install

Python 3.11+.

```bash
pip install -r requirements.txt
playwright install chromium
```

Playwright and WeasyPrint are the only non-stdlib dependencies. WeasyPrint is optional
at runtime: `report.html` is always written, and the PDF is skipped with a message if
WeasyPrint will not import (it needs system libraries on some platforms). Playwright is
only needed for a live crawl -- scoring, the census and the report run without it.

## Usage

```bash
python -m ui_audit https://example.com --max-pages 20 --out ./out
```

| Flag | Default | Meaning |
|---|---|---|
| `--max-pages` | 20 | pages to crawl, breadth-first from the start URL |
| `--out` | `./out` | output directory |
| `--timeout` | 20000 | per-page timeout in ms |
| `--headed` | off | run the browser headed, to watch the crawl |
| `--allow-offsite` | off | follow links off the starting host |
| `--respect-robots` | off | never request a page robots.txt disallows |
| `--pause` | 0 | least time between two page requests in ms, redirects included |
| `--quiet` | off | print only the summary |

Writes into `--out`:

- **`findings.json`** -- the schema payload (see the contract below)
- **`report.html`** -- self-contained, print-styled to A4
- **`report.pdf`** -- only if WeasyPrint imports

The headline it prints, and the line at the top of the report, is the money line:

```
23 font sizes · 9 button styles · 17 text colours · 48 of 210 text blocks below the
readability floor · 12 sub-minimum tap targets
```

Facts first. Every segment is a count you can verify by looking at the page, which is
the point -- a number someone can check invites a fix, while an absolute score invites
an argument about the scoring. The 0-100 health score is still there, reported after the
counts as a summary of them rather than as a grade.

## Use it as a library

```python
from ui_audit import analyze, build_census, write_report
from ui_audit.crawl import crawl

pages = crawl("https://example.com", max_pages=10)
findings, summary = analyze(pages)
census = build_census(pages)
write_report("https://example.com", findings, summary, census, out_dir="./out")
```

`pages` is just a list of `{"url", "title", "elements"}` dicts, so you can feed
`analyze()` a corpus from anywhere -- that is exactly how the selftest runs without a
browser.

---

## Thresholds and their provenance

Every threshold is tagged **SOURCED** or **CONVENTION** in `score.py`, and every one
states its unit. [`RESEARCH.md`](RESEARCH.md) carries the citations.

The distinction is load-bearing. A CONVENTION threshold is craft judgement -- worth
arguing with, and the finding built on it must not be worded as though a study backs the
number. Type-scale, padding-scale, colour and button counts are CONVENTION. The tap-target
floor and the body-size floor are SOURCED.

**Units are not interchangeable.** This tool measures CSS pixels throughout. Apple's
44 pt (~6.9 mm) and WCAG's 44 CSS px (~11.6 mm) share a number and nothing else, and
anything angular in origin (the body-size floor) states its assumed viewing distance.

## The six checks

### 1. Typography scale
Every rendered `font-size` on a text-bearing element, bucketed to 0.5px, counted
distinct. It also flags **near-duplicate pairs** -- two sizes within 1px of each other,
like 15px next to 16px. Nobody designs that pair on purpose; it is what happens when
there is no scale. A raw count alone misses it.

| Distinct sizes | Result |
|---|---|
| ≤ 6 | healthy, no finding |
| 7–9 | low (bumped to medium if near-duplicates exist) |
| 10–14 | medium |
| ≥ 15 | high |

### 2. Colour entropy
**Text colours**: parsed from `rgb()`/`rgba()`, fully transparent dropped, counted
distinct (≤6 fine · 7–10 low · 11–16 medium · ≥17 high).

**Button treatments**: buttons are found by tag (`<button>`, `<input type=submit|button|
reset>`), by `role="button"`, or by a class matching `\bbtn\b|button|\bcta\b`. Each is
fingerprinted as *(background, text colour, border width, border colour, radius bucket
capped at 24px)* and the distinct fingerprints are counted (≤2 fine · 3–4 low · 5–7
medium · ≥8 high). The radius cap means every pill shape counts as one treatment
instead of several.

### 3. Spacing and density
- **Line-height**: resolved to a ratio of font-size (`px` divides, unitless is already a
  ratio, `%` divides by 100). Explicit body blocks below **1.4** are flagged.
  `line-height: normal` is handled *separately*: it is counted and reported as context
  but never hard-flagged, because it is the browser default on every unstyled element
  and flagging it buries the real finding under false positives.
  1.4 is a **convention**, pinned to low severity: the controlled evidence finds no
  reading-speed penalty across this range and puts the point where comprehension
  actually suffers nearer a ratio of 1.0 (see [`RESEARCH.md`](RESEARCH.md)).
- **Padding scale**: distinct padding tuples, as a proxy for spacing-scale sprawl.
- **Cramped controls**: buttons and inputs whose vertical padding is under 0.3× their
  font size.

### 4. Body text size
Body copy rendering below **critical print size** -- the size under which reading stops
running at maximum speed. The floor is ~18 CSS px, derived from a consensus 0.2 deg of
visual angle measured as x-height (Legge & Bigelow 2011), at the CSS reference viewing
distance; independently corroborated by Rello et al. 2016, who found readability
flattening at 18 pt. Capped at medium severity on purpose: 16px is the browser default,
and falling under this line costs reading speed rather than causing a failure.

The check deliberately does **not** reuse the line-height measurement window, which
floors at 10px -- that would hide 8px legal print, which is exactly what it must catch.

### 5. Tap targets
Controls too small or too tightly packed to hit reliably, measured in absolute CSS px
from the bounding rects rather than proxied through padding. A target clears the bar at
24x24 CSS px, or via the spacing exception: a 24 CSS px *diameter* circle centred on its
bounding box must not intersect another target, nor another undersized target's circle.
~35 CSS px (9.2 mm) is the measured touch optimum (Parhi et al. 2006), reported as
context and never flagged against.

The ruler is WCAG 2.2 SC 2.5.8 (Level AA), because it is the best-specified one going --
but this is reported as a **usability pitfall, not a conformance verdict**. The finding
says "these are 20px, the floor is 24", which you can check; it does not say "you fail
WCAG", which this tool's approximated exception handling cannot fully stand behind. The
standard is cited in the evidence. See [`RESEARCH.md`](RESEARCH.md) for why the
accessibility tool may later own the same measurement as conformance without conflict.

Two of the five exceptions -- *user agent control* and *essential* -- cannot be detected
from rendered geometry, and *inline* is approximated by height relative to font size.
The finding says so in its own evidence: it narrows the list a human must review, it
does not close it.

### 6. Component consistency
Elements are grouped by class token. A token is checked when it reads like a component
(`btn|card|tile|badge|chip|nav|item|field|hero|price|product|modal|…`) or is used at
least 8 times; atomic-CSS utilities are excluded, since `text-sm` legitimately renders
many ways. Each element is fingerprinted as *(background, colour, border width, border
colour, radius, font weight)*. A token rendering with **≥3 distinct fingerprints** is
drift (medium); **≥5** is high.

This is the "no shared component layer" symptom: the same card, restyled locally on
every page that uses it.

### Plus: the component census
A static inventory -- type, inferred purpose, instance count, how many pages, and
global vs local (global = present on ≥80% of crawled pages). Purpose is inferred from
signal rules: `input[type=password]` means Login / Auth, `role="search"` or a
search-ish placeholder means Search, star glyphs or a `rating|review|testimonial` class
repeated 3+ times means Testimonials / Ratings, a card-ish class repeating 6+ times with
real children means a Card grid, and so on.

---

## Output schema -- the cross-tool contract

Every finding carries exactly these four fields, and they must match the other three
tools in the suite:

| Field | Type |
|---|---|
| `severity` | one of `critical`, `high`, `medium`, `low`, `info` |
| `impact` | prose: what this costs the user or the business |
| `effort` | one of `low`, `medium`, `high` |
| `fix` | prose: the concrete remedy |

They are validated on construction -- an out-of-vocabulary value raises `SchemaError`
rather than reaching the report.

Everything else a finding carries (`id`, `category`, `evidence`, `locations`, `tool`) is
**additive**. The shared WeasyPrint renderer must only rely on the four contract fields,
so extra keys can never break a shared render.

If the suite settles on different enum spellings, it is a one-tuple change:
`SEVERITIES` and `EFFORTS` in [`ui_audit/schema.py`](ui_audit/schema.py).

```json
{
  "tool": "ui",
  "site": "https://example.com",
  "health_score": 62,
  "summary": { "money_line": "23 font sizes · 9 button styles · 17 text colours" },
  "findings": [
    {
      "severity": "high",
      "impact": "23 distinct font sizes are rendered across 10 page(s) ...",
      "effort": "medium",
      "fix": "Define a type scale of 5-6 steps as CSS custom properties ...",
      "id": "ui.type.scale",
      "category": "Typography",
      "evidence": { "distinct_font_sizes": 23, "near_duplicate_pairs": [[15.0, 16.0]] },
      "locations": ["https://example.com/"],
      "tool": "ui"
    }
  ],
  "census": [
    { "type": "nav / role=navigation", "purpose": "Navigation", "pages": 10,
      "scope": "global", "instances": 20 }
  ]
}
```

Finding ids are namespaced `ui.*`: `ui.type.scale`, `ui.type.bodysize`,
`ui.colour.text`, `ui.colour.buttons`, `ui.spacing.lineheight`, `ui.spacing.scale`,
`ui.spacing.cramped`, `ui.target.size`, `ui.consistency.component`.

---

## How extraction works

One `page.evaluate()` per page pulls computed style plus bounding rect for every visible
element. `SCRIPT/STYLE/NOSCRIPT/TEMPLATE/HEAD` are skipped, along with zero-size rects,
`display:none`, `visibility:hidden` and `opacity:0`.

The field set is a deliberate superset of font-size and colour -- border, radius,
shadow, padding, weight and child counts are what make button fingerprinting and the
census possible at all, and they cannot be reconstructed afterwards.

`x` and `y` are document-absolute (scroll offset added). Both are needed for the
target-size check, whose spacing exception is a 2-D test -- a 24 CSS px circle centred
on each undersized target must clear its neighbours -- so a vertical coordinate alone
cannot answer it.

The important trick: **`textLen` and `text` are the element's own text only** -- direct
child text nodes, never descendants. That isolates leaf text, so a wrapper `<div>` does
not get counted as a text-bearing element and inflate every measurement.

The whole crawl and extraction runs in Python through the Playwright sync API; the
extraction JS is handed to `page.evaluate` as a string. One language, one process, no
Node side-car.

---

## Tests

```bash
python tests/selftest.py
```

Browser-free. It builds a synthetic two-page corpus -- a home page with sprawling type
and colour, six button treatments, tight leading, a `card` component restyled five ways,
star reviews and a search box, plus a login page with a password field -- runs the real
`analyze`, `build_census` and `write_report`, and asserts that every finding validates
against the schema, that `ui.type.scale` / `ui.colour.buttons` /
`ui.consistency.component` fire, and that the census contains `Login / Auth`, `Search`
and `Testimonials / Ratings`. It also asserts the inverse case: a page whose leading is
entirely `line-height: normal` is *not* flagged.

It passes with no browser and no WeasyPrint installed.

### Optional browser check

```bash
python tests/browser_check.py
```

Needs Playwright and Chromium (it skips cleanly without them). It runs `EXTRACT_JS`
against a real DOM and asserts the one thing a synthetic corpus cannot catch: that the
browser returns exactly the field set the fixtures assume, and that the own-text rule
and the visibility skips behave as the scorers expect.

### Live run

```bash
pip install -r requirements.txt
playwright install chromium
python -m ui_audit https://example.com --max-pages 10 --out ./out
```

Then open `./out/report.html`.

Verified against `https://www.python.org --max-pages 8` -- 2818 elements measured across
8 pages, in about 30 seconds:

```
16 font sizes · 3 button styles · 22 text colours
Health score: 44/100
5 finding(s): 3 high, 1 medium, 1 low
  [high] ui.colour.text
  [high] ui.consistency.component
  [high] ui.type.scale
  [medium] ui.spacing.scale
  [low] ui.colour.buttons
8 component type(s) in the census
```

---

## Layout

```
UI-TOOL/
  ui_audit/
    __init__.py      package surface
    crawl.py         same-origin BFS crawl (Playwright sync API)
    manners.py       robots.txt rules and the pause between page requests
    extract.py       the extraction JS + colour / line-height / element normalisers
    score.py         the four checks and their thresholds
    census.py        component census and purpose inference
    report.py        self-contained HTML, optional PDF, findings.json
    schema.py        the cross-tool contract
    __main__.py      python -m ui_audit
  tests/
    selftest.py      browser-free end-to-end selftest
    browser_check.py optional: verifies the extraction JS against a real DOM
```

Thresholds live as named module constants at the top of `score.py`, so a reviewer can
argue with a number rather than reverse-engineer an if-chain.

## Licence

MIT.
