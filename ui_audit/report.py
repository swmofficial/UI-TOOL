"""Report rendering: self-contained HTML, plus PDF when WeasyPrint is available.

    The styling of one card is UI; 300 cards with no pagination is UX.

``report.html`` is always written and is fully self-contained -- no external CSS, fonts
or images -- so it opens from disk, mails cleanly, and prints to A4 as-is.
``report.pdf`` is written only when WeasyPrint imports. PDF is a nice-to-have and must
never be able to fail the run.

The renderer only relies on the four contract fields of a finding (severity, impact,
effort, fix); everything else it displays is additive and is skipped when absent. That
is what lets the suite share one renderer across all four tools.
"""

from __future__ import annotations

import html
import json
import os
from typing import Any, Dict, Iterable, List

from .schema import SEVERITIES, Finding, findings_payload, health_score, sort_findings

CATEGORY_ORDER = [
    # Tap targets lead: of everything here, a control someone cannot reliably hit is
    # the one a visitor actually feels. It is measured against a published standard,
    # but it is reported as a pitfall, not as a conformance verdict.
    "Tap targets",
    "Typography",
    "Colour",
    "Spacing and density",
    "Component consistency",
]

SEVERITY_COLOURS = {
    "critical": "#7f1d1d",
    "high": "#b91c1c",
    "medium": "#b45309",
    "low": "#1d4ed8",
    "info": "#475569",
}

CSS = """
@page { size: A4; margin: 14mm 13mm; }
* { box-sizing: border-box; }
body {
  margin: 0; padding: 0 20px 40px;
  font: 14px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  color: #17202b; background: #fff; max-width: 940px; margin: 0 auto;
}
h1, h2, h3 { line-height: 1.25; margin: 0; }
.masthead { border-bottom: 3px solid #17202b; padding: 26px 0 18px; margin-bottom: 22px; }
.tool { font-size: 11px; letter-spacing: .16em; text-transform: uppercase; color: #64748b; }
.masthead h1 { font-size: 26px; margin: 6px 0 14px; word-break: break-word; }
/* The money line is the headline: every countable fact, checkable against the page. */
.money {
  font-size: 22px; font-weight: 700; line-height: 1.45; padding: 14px 16px;
  border-radius: 6px; background: #f1f5f9; border-left: 5px solid #17202b;
}
.meta { color: #64748b; font-size: 12px; margin-top: 12px; }
.stats { display: flex; flex-wrap: wrap; gap: 10px; margin: 0 0 26px; }
.stat { flex: 1 1 130px; border: 1px solid #e2e8f0; border-radius: 6px; padding: 10px 12px; }
.stat .n { font-size: 20px; font-weight: 700; }
.stat .l { font-size: 11px; color: #64748b; text-transform: uppercase; letter-spacing: .07em; }
.stat.score-stat { background: #f8fafc; }
.stat.score-stat .n { color: #475569; }
h2.cat {
  font-size: 12px; letter-spacing: .14em; text-transform: uppercase; color: #64748b;
  border-bottom: 1px solid #e2e8f0; padding-bottom: 6px; margin: 28px 0 14px;
}
.finding {
  border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px 16px; margin-bottom: 14px;
  break-inside: avoid; page-break-inside: avoid;
}
.finding-head { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }
.chip {
  color: #fff; font-size: 10px; font-weight: 700; letter-spacing: .1em;
  text-transform: uppercase; padding: 3px 8px; border-radius: 999px;
}
.fid { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 12px; color: #475569; }
.effort { margin-left: auto; font-size: 11px; color: #64748b; text-transform: uppercase; letter-spacing: .08em; }
.finding p { margin: 10px 0 0; }
.label { font-size: 11px; letter-spacing: .1em; text-transform: uppercase; color: #64748b; }
.locations { font-size: 12px; color: #475569; margin-top: 10px; word-break: break-all; }
details { margin-top: 10px; }
summary { cursor: pointer; font-size: 12px; color: #475569; }
pre {
  background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px; padding: 10px;
  font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 11px;
  white-space: pre-wrap; word-break: break-word; overflow-x: auto; margin: 8px 0 0;
}
table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
th, td { text-align: left; padding: 7px 9px; border-bottom: 1px solid #e2e8f0; vertical-align: top; }
th { font-size: 11px; letter-spacing: .08em; text-transform: uppercase; color: #64748b; }
tr { break-inside: avoid; page-break-inside: avoid; }
.tag { display: inline-block; font-size: 10px; font-weight: 700; line-height: 1.6;
       text-transform: uppercase; letter-spacing: .08em; padding: 1px 8px;
       border-radius: 999px; background: #e2e8f0; color: #334155; }
.tag.global { background: #dbeafe; color: #1e40af; }
.clean { border: 1px solid #bbf7d0; background: #f0fdf4; border-radius: 8px; padding: 14px 16px; }
footer { margin-top: 34px; padding-top: 14px; border-top: 1px solid #e2e8f0; font-size: 11px; color: #64748b; }
@media print { body { padding: 0; } details { display: none; } }
"""

BOUNDARY_NOTE = (
    "This is a UI audit: the styling of individual elements. Anything relational -- "
    "unbounded lists and pagination, competing calls to action, form friction, "
    "duplicated navigation, information architecture -- is out of scope by design and "
    "belongs to the UX audit. The styling of one card is UI; 300 cards with no "
    "pagination is UX."
)


def _e(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def _stat(number: Any, label: str, cls: str = "") -> str:
    return '<div class="stat{}"><div class="n">{}</div><div class="l">{}</div></div>'.format(
        (" " + cls) if cls else "", _e(number), _e(label)
    )


def _finding_html(finding: Dict[str, Any]) -> str:
    severity = finding.get("severity", "info")
    colour = SEVERITY_COLOURS.get(severity, "#475569")
    parts = ['<div class="finding">']
    parts.append('<div class="finding-head">')
    parts.append(
        '<span class="chip" style="background:{}">{}</span>'.format(colour, _e(severity))
    )
    if finding.get("id"):
        parts.append('<span class="fid">{}</span>'.format(_e(finding["id"])))
    parts.append(
        '<span class="effort">Effort: {}</span>'.format(_e(finding.get("effort", "")))
    )
    parts.append("</div>")

    parts.append(
        '<p><span class="label">Impact</span><br>{}</p>'.format(_e(finding.get("impact", "")))
    )
    parts.append(
        '<p><span class="label">Fix</span><br>{}</p>'.format(_e(finding.get("fix", "")))
    )

    locations = finding.get("locations") or []
    if locations:
        parts.append(
            '<div class="locations"><span class="label">Seen on</span><br>{}</div>'.format(
                "<br>".join(_e(u) for u in locations)
            )
        )

    evidence = finding.get("evidence")
    if evidence:
        parts.append(
            "<details><summary>Evidence</summary><pre>{}</pre></details>".format(
                _e(json.dumps(evidence, indent=2, ensure_ascii=False))
            )
        )

    parts.append("</div>")
    return "".join(parts)


def _census_html(census: List[Dict[str, Any]]) -> str:
    if not census:
        return "<p>No components detected.</p>"
    rows = []
    for row in census:
        scope = row.get("scope", "local")
        detail = row.get("detail") or ""
        rows.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td>"
            '<td><span class="tag {}">{}</span></td><td>{}</td></tr>'.format(
                _e(row.get("purpose", "")),
                _e(row.get("type", "")) + (" <em>{}</em>".format(_e(detail)) if detail else ""),
                _e(row.get("instances", 0)),
                _e(row.get("pages", 0)),
                _e(scope),
                _e(scope),
                _e(int(round(float(row.get("page_share", 0)) * 100))) + "%",
            )
        )
    return (
        "<table><thead><tr>"
        "<th>Inferred purpose</th><th>Type</th><th>Instances</th>"
        "<th>Pages</th><th>Scope</th><th>Coverage</th>"
        "</tr></thead><tbody>{}</tbody></table>".format("".join(rows))
    )


def render_html(
    site: str,
    findings: Iterable[Finding],
    summary: Dict[str, Any] | None = None,
    census: List[Dict[str, Any]] | None = None,
) -> str:
    """Render the whole report as one self-contained HTML document."""
    findings = sort_findings(findings)
    dicts = [f.to_dict() if isinstance(f, Finding) else dict(f) for f in findings]
    summary = dict(summary or {})
    census = list(census or [])

    payload = findings_payload(site, findings, summary, census)
    score = summary.get("health_score", health_score(findings))
    money = summary.get("money_line", "")

    counts = {s: sum(1 for f in dicts if f.get("severity") == s) for s in SEVERITIES}

    head = [
        "<!doctype html>",
        '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        "<title>UI audit -- {}</title>".format(_e(site)),
        "<style>{}</style></head><body>".format(CSS),
        # Facts lead. The money line is every countable fact in one sentence, and each
        # one can be checked against the page itself. The 0-100 score follows as
        # supporting context: an absolute score invites "says who?", a count does not.
        '<header class="masthead">',
        '<div class="tool">UI audit</div>',
        "<h1>{}</h1>".format(_e(site)),
        '<div class="money">{}</div>'.format(_e(money)) if money else "",
        '<div class="meta">{} page(s) &middot; {} elements measured &middot; generated {}</div>'.format(
            _e(summary.get("pages", 0)),
            _e(summary.get("elements", 0)),
            _e(payload["generated_at"]),
        ),
        "</header>",
        '<section class="stats">',
        _stat(summary.get("font_sizes", 0), "Font sizes"),
        _stat(summary.get("button_styles", 0), "Button styles"),
        _stat(summary.get("text_colours", 0), "Text colours"),
        _stat(summary.get("small_text_blocks", 0), "Small text blocks"),
        _stat(summary.get("sub_minimum_targets", 0), "Sub-min targets"),
        _stat(len(dicts), "Findings"),
        _stat(len(census), "Component types"),
        _stat(score, "Health / 100", cls="score-stat"),
        "</section>",
    ]

    body: List[str] = []
    if dicts:
        severity_line = ", ".join(
            "{} {}".format(counts[s], s) for s in SEVERITIES if counts[s]
        )
        body.append(
            '<p class="meta">{} finding(s): {}.</p>'.format(len(dicts), _e(severity_line))
        )
        seen = set()
        categories = [c for c in CATEGORY_ORDER] + [
            f.get("category", "") for f in dicts if f.get("category") not in CATEGORY_ORDER
        ]
        for category in categories:
            if category in seen:
                continue
            seen.add(category)
            group = [f for f in dicts if f.get("category") == category]
            if not group:
                continue
            body.append('<h2 class="cat">{}</h2>'.format(_e(category or "Other")))
            body.extend(_finding_html(f) for f in group)
    else:
        body.append(
            '<div class="clean"><strong>No UI findings.</strong> Every check came back '
            "within threshold: the type scale, colour palette, spacing and component "
            "treatments are all consistent.</div>"
        )

    body.append('<h2 class="cat">Component census</h2>')
    body.append(_census_html(census))

    body.append(
        "<footer>{}<br><br>Generated by ui_audit. Findings carry the shared "
        "severity / impact / effort / fix contract.</footer>".format(_e(BOUNDARY_NOTE))
    )
    body.append("</body></html>")

    return "".join(p for p in head + body if p)


def write_report(
    site: str,
    findings: Iterable[Finding],
    summary: Dict[str, Any] | None = None,
    census: List[Dict[str, Any]] | None = None,
    out_dir: str = "./out",
) -> Dict[str, Any]:
    """Write ``findings.json`` and ``report.html`` always, ``report.pdf`` if possible.

    Returns the paths written plus a ``pdf_error`` string when the PDF was skipped.
    WeasyPrint is optional at runtime: a missing or broken install must never fail
    the run.
    """
    findings = sort_findings(findings)
    os.makedirs(out_dir, exist_ok=True)

    payload = findings_payload(site, findings, summary, census)
    json_path = os.path.join(out_dir, "findings.json")
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)

    html_doc = render_html(site, findings, summary, census)
    html_path = os.path.join(out_dir, "report.html")
    with open(html_path, "w", encoding="utf-8") as fh:
        fh.write(html_doc)

    result = {"json": json_path, "html": html_path, "pdf": None, "pdf_error": ""}

    try:
        from weasyprint import HTML  # type: ignore

        pdf_path = os.path.join(out_dir, "report.pdf")
        HTML(string=html_doc, base_url=out_dir).write_pdf(pdf_path)
        result["pdf"] = pdf_path
    except Exception as exc:  # noqa: BLE001 -- PDF is optional, never fatal
        result["pdf_error"] = "{}: {}".format(type(exc).__name__, exc)

    return result
