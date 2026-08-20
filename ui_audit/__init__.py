"""ui_audit -- a standalone UI audit: does this site *look* right?

    The styling of one card is UI; 300 cards with no pagination is UX.

One of four independent site-audit tools (SEO, accessibility, UI, UX). Each runs on its
own -- own crawler, own extraction, own report. They are a suite only in that they share
an output schema (severity / impact / effort / fix) and a clean UI/UX boundary.

This tool checks four things, statically, per element:

1. Typography scale -- how many distinct rendered font-sizes exist
2. Colour entropy -- distinct text colours and distinct button treatments
3. Spacing and density -- line-height, padding-scale sprawl, cramped controls
4. Component consistency -- one component rendered several different ways

plus a static component census: type, inferred purpose, pages, global-vs-local,
instance counts.

Everything relational -- pagination, CTA competition, form friction, navigation
duplication, information architecture -- belongs to the UX tool and is out of scope here.
"""

from .census import build_census
from .extract import EXTRACT_JS, element
from .report import render_html, write_report
from .schema import (
    CONTRACT_FIELDS,
    EFFORTS,
    SEVERITIES,
    Finding,
    SchemaError,
    findings_payload,
    health_score,
    validate_contract,
)
from .score import analyze

__version__ = "1.0.0"

__all__ = [
    "analyze",
    "build_census",
    "render_html",
    "write_report",
    "findings_payload",
    "health_score",
    "validate_contract",
    "Finding",
    "SchemaError",
    "SEVERITIES",
    "EFFORTS",
    "CONTRACT_FIELDS",
    "EXTRACT_JS",
    "element",
    "__version__",
]
