"""Output schema -- the cross-tool contract shared by the SEO / accessibility / UI / UX tools.

    The styling of one card is UI; 300 cards with no pagination is UX.

Every finding carries exactly four *contract* fields, and these must match the other
three tools in the suite:

    severity  in {critical, high, medium, low, info}
    impact    free text -- what this costs the user or the business
    effort    in {low, medium, high}
    fix       free text -- the concrete remedy

Everything else on a Finding (``id``, ``category``, ``evidence``, ``locations``,
``tool``) is *additive*. The shared WeasyPrint renderer must only ever rely on the
four contract fields, so extra keys can never break a shared render.

The controlled vocabularies live in ``SEVERITIES`` / ``EFFORTS``. If the suite settles
on different spellings, changing them is a one-tuple edit in this file.
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List

#: Controlled vocabulary -- severity. Ordered most severe first.
SEVERITIES = ("critical", "high", "medium", "low", "info")

#: Controlled vocabulary -- effort.
EFFORTS = ("low", "medium", "high")

#: The four fields every tool in the suite must emit for every finding.
CONTRACT_FIELDS = ("severity", "impact", "effort", "fix")

#: Deduction applied to the 0-100 health score, per finding, by severity.
SEVERITY_WEIGHTS = {"critical": 25, "high": 15, "medium": 8, "low": 3, "info": 0}

#: Sort key: lower is more severe.
SEVERITY_ORDER = {s: i for i, s in enumerate(SEVERITIES)}

#: Which tool in the suite produced these findings.
TOOL = "ui"

SCHEMA_VERSION = 1


class SchemaError(ValueError):
    """Raised when a finding violates the cross-tool contract."""


def validate_contract(data: Dict[str, Any], where: str = "finding") -> None:
    """Raise :class:`SchemaError` unless ``data`` satisfies the four-field contract.

    Additive fields are ignored -- they are explicitly allowed.
    """
    if not isinstance(data, dict):
        raise SchemaError(f"{where}: expected a dict, got {type(data).__name__}")

    for key in CONTRACT_FIELDS:
        if key not in data:
            raise SchemaError(f"{where}: missing contract field {key!r}")

    severity = data["severity"]
    if severity not in SEVERITIES:
        raise SchemaError(
            f"{where}: severity {severity!r} not in {SEVERITIES}"
        )

    effort = data["effort"]
    if effort not in EFFORTS:
        raise SchemaError(f"{where}: effort {effort!r} not in {EFFORTS}")

    for key in ("impact", "fix"):
        value = data[key]
        if not isinstance(value, str) or not value.strip():
            raise SchemaError(f"{where}: {key} must be a non-empty string")


@dataclass
class Finding:
    """One audit finding.

    The first four fields are the cross-tool contract and are validated on
    construction. The rest are additive and UI-tool specific.
    """

    severity: str
    impact: str
    effort: str
    fix: str
    id: str = ""
    category: str = ""
    evidence: Dict[str, Any] = field(default_factory=dict)
    locations: List[str] = field(default_factory=list)
    tool: str = TOOL

    def __post_init__(self) -> None:
        validate_contract(
            {
                "severity": self.severity,
                "impact": self.impact,
                "effort": self.effort,
                "fix": self.fix,
            },
            where=self.id or "finding",
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            # contract
            "severity": self.severity,
            "impact": self.impact,
            "effort": self.effort,
            "fix": self.fix,
            # additive
            "id": self.id,
            "category": self.category,
            "evidence": self.evidence,
            "locations": list(self.locations),
            "tool": self.tool,
        }


def sort_findings(findings: Iterable[Finding]) -> List[Finding]:
    """Most severe first, then by id for a stable order."""
    return sorted(findings, key=lambda f: (SEVERITY_ORDER.get(f.severity, 99), f.id))


def health_score(findings: Iterable[Finding]) -> int:
    """Simple severity-weighted deduction from 100, clamped to 0-100."""
    score = 100
    for f in findings:
        score -= SEVERITY_WEIGHTS.get(f.severity, 0)
    return max(0, min(100, score))


def findings_payload(
    site: str,
    findings: Iterable[Finding],
    summary: Dict[str, Any] | None = None,
    census: List[Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    """The ``findings.json`` payload."""
    findings = sort_findings(findings)
    return {
        "tool": TOOL,
        "schema_version": SCHEMA_VERSION,
        "site": site,
        "generated_at": _dt.datetime.now(_dt.timezone.utc)
        .replace(microsecond=0)
        .isoformat(),
        "health_score": health_score(findings),
        "summary": dict(summary or {}),
        "findings": [f.to_dict() for f in findings],
        "census": list(census or []),
    }
