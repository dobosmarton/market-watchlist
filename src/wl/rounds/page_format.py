"""The fixed parts of a company page: its headings, labels and lines, as every step reads them."""

from __future__ import annotations

import re

STATUS = "**Research status:**"  # the header line: its status and As of change every round
BUSINESS = "Business and market question"
KEY_FACTS = "**Key facts:**"
FACT_SEPARATOR = " · "
THESIS = "**Thesis to test:**"
SIGNALS = "Signals to track"
RISKS = "Risks to investigate"
METRICS = "Metric history"
LOG = "Evidence and decision log"
UPDATE = "## Research update: "
RETIRED = "## Retired: "

REPORTED = "Reported evidence"
NEWS = "News since last update"
PRICE = "Price and market snapshot"
INTERPRETATION = "Interpretation (inference)"
NEXT = "What to check next"
UPDATE_PARTS = (REPORTED, NEWS, PRICE, INTERPRETATION, NEXT)

FILLER = re.compile(r"\b(notably|robust|delve|it's worth noting|key takeaway)\b", re.IGNORECASE)
EM_DASH = "—"
LINK = re.compile(r"\[([^\]]*)\]\(([^)\s]*)\)")
