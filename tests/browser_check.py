"""Optional browser check: verify EXTRACT_JS against a real Chromium DOM.

    The styling of one card is UI; 300 cards with no pagination is UX.

``selftest.py`` is the test that matters and runs with no browser. This one needs
Playwright and Chromium, and exists to catch the one thing the synthetic corpus cannot:
**fixture drift**. It asserts that a real browser returns exactly the field set in
``ELEMENT_DEFAULTS``, and that the own-text rule, the visibility skips and the style
capture all behave the way the scorers assume.

    playwright install chromium
    python tests/browser_check.py
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ui_audit.extract import ELEMENT_DEFAULTS, EXTRACT_JS, MAX_ELEMENTS_PER_PAGE  # noqa: E402

HTML = """
<!doctype html><html><body style="margin:0">
<div id="wrapper" style="padding:16px 24px">
  <p id="copy" style="font-size:16px;line-height:18px;color:#374151">
     This is a paragraph of body copy long enough to be measured.
  </p>
</div>
<button id="cta" style="background:#2563eb;color:#fff;border:0;border-radius:9999px;
        padding:12px 16px;font-size:16px">Buy now</button>
<div id="none" style="display:none">hidden</div>
<div id="invis" style="visibility:hidden">invisible</div>
<div id="zero" style="opacity:0">transparent</div>
<div id="empty" style="width:0;height:0">zerosize</div>
<span id="stars">&#9733;&#9733;&#9733;&#9734;&#9734;</span>
<input id="search" type="search" placeholder="Search products">
<script>var x = 1;</script>
</body></html>
"""

FAILED = []


def check(label: str, condition: bool, detail: object = "") -> None:
    print(("  PASS  " if condition else "  FAIL  ") + label + ("  " + str(detail) if detail != "" else ""))
    if not condition:
        FAILED.append(label)


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright is not installed -- skipping the browser check.")
        print("  pip install -r requirements.txt && playwright install chromium")
        return 0

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.set_content(HTML)
        records = page.evaluate(EXTRACT_JS, MAX_ELEMENTS_PER_PAGE)
        browser.close()

    by_id = {r["id"]: r for r in records if r["id"]}
    print("extracted {} records: {}".format(len(records), sorted(by_id)))

    check("wrapper div has NO own text", by_id["wrapper"]["textLen"] == 0)
    check("paragraph has own text", by_id["copy"]["textLen"] > 20, by_id["copy"]["textLen"])
    check("display:none is skipped", "none" not in by_id)
    check("visibility:hidden is skipped", "invis" not in by_id)
    check("opacity:0 is skipped", "zero" not in by_id)
    check("a zero-size rect is skipped", "empty" not in by_id)
    check("SCRIPT is skipped", not any(r["tag"] == "SCRIPT" for r in records))
    check("font-size is a float in px", by_id["copy"]["fontSize"] == 16)
    check("line-height comes back raw", by_id["copy"]["lineHeight"] == "18px")
    check("colour is rgb()", by_id["copy"]["color"].startswith("rgb"), by_id["copy"]["color"])
    check("padding is captured per edge",
          by_id["wrapper"]["padT"] == 16 and by_id["wrapper"]["padL"] == 24)
    check("button background is captured", by_id["cta"]["bg"] == "rgb(37, 99, 235)")
    check("a pill radius is captured", by_id["cta"]["borderRadius"] >= 100)
    check("child elements are counted", by_id["wrapper"]["childEls"] == 1)
    check("star glyphs survive extraction", "★" in by_id["stars"]["text"])
    check("placeholder is captured", by_id["search"]["placeholder"] == "Search products")
    check("input type is captured", by_id["search"]["type"] == "search")
    check(
        "the browser returns exactly the ELEMENT_DEFAULTS field set",
        set(records[0]) == set(ELEMENT_DEFAULTS),
        sorted(set(records[0]) ^ set(ELEMENT_DEFAULTS)),
    )

    print("")
    if FAILED:
        print("{} failed".format(len(FAILED)))
        return 1
    print("extraction verified in a real browser")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
