"""Per-element extraction: the browser-side JS, plus the normalisers scoring needs.

    The styling of one card is UI; 300 cards with no pagination is UX.

One ``page.evaluate()`` per page returns a flat list of element records -- computed
style plus bounding rect for every *visible* element. The record set is deliberately a
superset of "font-size and colour": button fingerprinting and the component census also
need border, radius, shadow, padding, weight and child counts, and a naive extractor
cannot reconstruct those afterwards.

``x`` / ``y`` are document-absolute (scroll offset added), not viewport-relative, so
geometry stays comparable across a page. Both are needed for the WCAG 2.5.8 target-size
check: its spacing exception is a 2-D test -- a 24 CSS px circle centred on each
undersized target must not intersect its neighbours -- so a vertical coordinate alone
cannot answer it.

The important trick is ``textLen`` / ``text``: they hold the OWN text of an element --
direct child text nodes only, never descendants. That isolates leaf text, so a wrapper
``<div>`` around a paragraph is not itself counted as a text-bearing element.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional, Tuple

#: Hard cap on records returned per page, so one pathological DOM cannot blow up memory.
MAX_ELEMENTS_PER_PAGE = 4000

EXTRACT_JS = r"""
(maxElements) => {
  const SKIP = new Set(['SCRIPT','STYLE','NOSCRIPT','TEMPLATE','HEAD','META','LINK','TITLE','BASE','BR']);
  const out = [];
  const root = document.body;
  if (!root) return out;
  const nodes = root.querySelectorAll('*');
  for (let i = 0; i < nodes.length; i++) {
    if (out.length >= maxElements) break;
    const el = nodes[i];
    if (SKIP.has(el.tagName)) continue;

    const rect = el.getBoundingClientRect();
    if (!rect || rect.width <= 0 || rect.height <= 0) continue;

    const cs = window.getComputedStyle(el);
    if (!cs) continue;
    if (cs.display === 'none') continue;
    if (cs.visibility === 'hidden' || cs.visibility === 'collapse') continue;
    if (parseFloat(cs.opacity) === 0) continue;

    // OWN text only: direct child text nodes, never descendants.
    let own = '';
    for (let j = 0; j < el.childNodes.length; j++) {
      const n = el.childNodes[j];
      if (n.nodeType === 3) own += n.nodeValue;
    }
    own = own.replace(/\s+/g, ' ').trim();

    const num = (v) => { const f = parseFloat(v); return isNaN(f) ? 0 : Math.round(f * 100) / 100; };

    out.push({
      tag: el.tagName,
      cls: (typeof el.className === 'string' ? el.className : '').slice(0, 240),
      id: (el.id || '').slice(0, 120),
      role: el.getAttribute('role') || '',
      type: el.getAttribute('type') || '',
      href: el.hasAttribute('href') ? 1 : 0,
      placeholder: (el.getAttribute('placeholder') || '').slice(0, 120),
      ariaLabel: (el.getAttribute('aria-label') || '').slice(0, 120),
      fontSize: num(cs.fontSize),
      lineHeight: cs.lineHeight || '',
      fontWeight: (cs.fontWeight || '').toString(),
      fontFamily: (cs.fontFamily || '').slice(0, 120),
      color: cs.color || '',
      bg: cs.backgroundColor || '',
      borderWidth: num(cs.borderTopWidth),
      borderStyle: cs.borderTopStyle || '',
      borderColor: cs.borderTopColor || '',
      borderRadius: num(cs.borderTopLeftRadius),
      boxShadow: (cs.boxShadow || '').slice(0, 160),
      padT: num(cs.paddingTop),
      padR: num(cs.paddingRight),
      padB: num(cs.paddingBottom),
      padL: num(cs.paddingLeft),
      w: Math.round(rect.width),
      h: Math.round(rect.height),
      x: Math.round(rect.left + window.scrollX),
      y: Math.round(rect.top + window.scrollY),
      childEls: el.children.length,
      textLen: own.length,
      text: own.slice(0, 48)
    });
  }
  return out;
}
"""

#: Default record. Also the canonical field list -- fixtures build on top of this.
ELEMENT_DEFAULTS: Dict[str, Any] = {
    "tag": "DIV",
    "cls": "",
    "id": "",
    "role": "",
    "type": "",
    "href": 0,
    "placeholder": "",
    "ariaLabel": "",
    "fontSize": 16.0,
    "lineHeight": "normal",
    "fontWeight": "400",
    "fontFamily": "system-ui",
    "color": "rgb(0, 0, 0)",
    "bg": "rgba(0, 0, 0, 0)",
    "borderWidth": 0.0,
    "borderStyle": "none",
    "borderColor": "rgb(0, 0, 0)",
    "borderRadius": 0.0,
    "boxShadow": "none",
    "padT": 0.0,
    "padR": 0.0,
    "padB": 0.0,
    "padL": 0.0,
    "w": 100,
    "h": 20,
    "x": 0,
    "y": 0,
    "childEls": 0,
    "textLen": 0,
    "text": "",
}


def element(**overrides: Any) -> Dict[str, Any]:
    """Build an element record on top of :data:`ELEMENT_DEFAULTS`.

    Used by the browser-free selftest to build a synthetic corpus. ``textLen`` is
    derived from ``text`` unless it is given explicitly.
    """
    rec = dict(ELEMENT_DEFAULTS)
    rec.update(overrides)
    if "text" in overrides and "textLen" not in overrides:
        rec["textLen"] = len(overrides["text"] or "")
    return rec


# --------------------------------------------------------------------------- colour

_RGB_RE = re.compile(r"rgba?\(\s*([^)]+)\)", re.I)
_HEX_RE = re.compile(r"^#([0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8})$", re.I)


def parse_color(value: Optional[str]) -> Optional[Tuple[int, int, int, float]]:
    """Parse a computed colour into ``(r, g, b, alpha)``.

    Returns ``None`` for unparseable values and for the keyword ``transparent``.
    Handles ``rgb()`` and ``rgba()`` (what computed style returns) plus hex (what
    hand-written fixtures tend to use).
    """
    if not value:
        return None
    v = str(value).strip().lower()
    if v in ("transparent", "none", "initial", "inherit", "unset", "currentcolor"):
        return None

    m = _RGB_RE.search(v)
    if m:
        parts = [p.strip() for p in re.split(r"[,/\s]+", m.group(1)) if p.strip()]
        if len(parts) < 3:
            return None
        try:
            rgb = tuple(int(round(float(p.rstrip("%")))) for p in parts[:3])
            alpha = float(parts[3].rstrip("%")) if len(parts) > 3 else 1.0
        except ValueError:
            return None
        return (rgb[0], rgb[1], rgb[2], round(alpha, 2))

    m = _HEX_RE.match(v)
    if m:
        h = m.group(1)
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h)
        alpha = round(int(h[6:8], 16) / 255, 2) if len(h) == 8 else 1.0
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)

    return None


def norm_color(value: Optional[str]) -> str:
    """Normalise a colour for fingerprinting. Fully transparent collapses to one token."""
    parsed = parse_color(value)
    if parsed is None:
        return "transparent"
    r, g, b, a = parsed
    if a == 0:
        return "transparent"
    if a >= 1:
        return "rgb({}, {}, {})".format(r, g, b)
    return "rgba({}, {}, {}, {})".format(r, g, b, a)


def text_color_key(value: Optional[str]) -> Optional[str]:
    """Distinct-text-colour key. ``None`` means do not count it: alpha 0 or unparseable."""
    parsed = parse_color(value)
    if parsed is None or parsed[3] == 0:
        return None
    return norm_color(value)


# ---------------------------------------------------------------------- line-height

#: Browsers render ``line-height: normal`` at roughly 1.2x for most Latin faces.
NORMAL_LINE_HEIGHT = 1.2


def line_height_ratio(raw: Optional[str], font_size: float) -> Tuple[Optional[float], bool]:
    """Resolve a computed ``line-height`` to a ratio of font-size.

    Returns ``(ratio, is_normal)``. A ``px`` value divides by font-size, a unitless
    number is already a ratio, ``%`` divides by 100. ``normal`` returns
    ``(NORMAL_LINE_HEIGHT, True)`` and the caller MUST treat that separately: it is
    reported as context and never hard-flagged, because flagging it drowns the real
    finding in false positives.
    """
    if raw is None:
        return (None, False)
    v = str(raw).strip().lower()
    if not v:
        return (None, False)
    if v == "normal":
        return (NORMAL_LINE_HEIGHT, True)
    try:
        if v.endswith("px"):
            if not font_size:
                return (None, False)
            return (round(float(v[:-2]) / float(font_size), 3), False)
        if v.endswith("%"):
            return (round(float(v[:-1]) / 100.0, 3), False)
        return (round(float(v), 3), False)
    except (ValueError, ZeroDivisionError):
        return (None, False)


# ------------------------------------------------------------------- element tests

BUTTON_CLASS_RE = re.compile(r"\bbtn\b|button|\bcta\b", re.I)
INPUT_BUTTON_TYPES = {"submit", "button", "reset"}
TEXT_INPUT_TYPES = {
    "", "text", "email", "tel", "url", "number", "search", "password",
    "date", "time", "datetime-local", "month", "week",
}


def tag_of(el: Dict[str, Any]) -> str:
    return str(el.get("tag") or "").upper()


def is_button(el: Dict[str, Any]) -> bool:
    """``<button>``, a button-ish ``<input>``, ``role=button``, or a btn/button/cta class."""
    tag = tag_of(el)
    if tag == "BUTTON":
        return True
    if tag == "INPUT" and str(el.get("type") or "").lower() in INPUT_BUTTON_TYPES:
        return True
    if str(el.get("role") or "").lower() == "button":
        return True
    return bool(BUTTON_CLASS_RE.search(str(el.get("cls") or "")))


def is_text_field(el: Dict[str, Any]) -> bool:
    """Text input, select or textarea."""
    tag = tag_of(el)
    if tag in ("SELECT", "TEXTAREA"):
        return True
    if tag == "INPUT":
        return str(el.get("type") or "").lower() in TEXT_INPUT_TYPES
    return False


def is_control(el: Dict[str, Any]) -> bool:
    """Anything a user clicks or types into -- the population for cramped density."""
    return is_button(el) or is_text_field(el)


def radius_bucket(radius: float, cap: float = 24.0, step: float = 2.0) -> float:
    """Bucket a border-radius to ``step`` px and cap it at ``cap``.

    The cap collapses every pill shape (9999px, 999px, 100px) into one treatment, so
    two pill buttons are not scored as two different styles over a value nobody sees.
    """
    try:
        r = max(0.0, float(radius or 0))
    except (TypeError, ValueError):
        r = 0.0
    return min(float(cap), round(r / step) * step)


def bucket_font_size(size: float, step: float = 0.5) -> float:
    """Bucket a font-size to ``step`` px, so 15.996px and 16px are one size."""
    try:
        s = float(size or 0)
    except (TypeError, ValueError):
        return 0.0
    return round(round(s / step) * step, 2)


def class_tokens(el: Dict[str, Any]) -> list:
    """Lowercased class tokens for one element."""
    return [t for t in str(el.get("cls") or "").lower().split() if t]


def iter_elements(pages):
    """Yield ``(url, element)`` pairs across a whole crawl result."""
    for page in pages or []:
        url = page.get("url", "")
        for el in page.get("elements") or []:
            yield url, el
