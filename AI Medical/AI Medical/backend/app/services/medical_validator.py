"""Deterministic Python medical validation (never LLM-guessed ranges or diagnoses)."""

import re

from app.schemas.analysis import (
    RawExtractedTest,
    ReferenceRange,
    ValidatedTestItem,
)
from app.schemas.common import RangeStatus, ReliabilityLevel

_NUMERIC_PREFIX_RE = re.compile(r"^\s*([+-]?\d+(?:,\d{3})*(?:\.\d+)?)\s*$")


def parse_numeric_value(raw_value: float | str | None) -> float | None:
    """Parse strict numeric test results cleanly without guessing partial strings."""
    if raw_value is None or isinstance(raw_value, bool):
        return None
    if isinstance(raw_value, (int, float)):
        return float(raw_value)
    match = _NUMERIC_PREFIX_RE.match(str(raw_value))
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", ""))
    except ValueError:
        return None


def check_reference_range(
    value: float | None,
    lower: float | None,
    upper: float | None,
) -> RangeStatus:
    """Compare a numeric test value deterministically against report-printed bounds."""
    if lower is None and upper is None:
        return "range_not_provided"
    if value is None:
        return "unknown"
    if lower is not None and upper is not None and lower > upper:
        return "invalid_range"
    if lower is not None and value < lower:
        return "below_report_range"
    if upper is not None and value > upper:
        return "above_report_range"
    return "within_report_range"


def validate_test_item(
    raw: RawExtractedTest,
    reliability: ReliabilityLevel,
) -> ValidatedTestItem:
    """Validate an extracted test record and compute deterministic range status."""
    label = (raw.name or "").strip() or "Unidentified Test"
    ref: ReferenceRange | None = raw.reference_range

    numeric_val = parse_numeric_value(raw.value)
    lower = ref.lower if ref else None
    upper = ref.upper if ref else None

    range_status = check_reference_range(numeric_val, lower, upper)

    return ValidatedTestItem(
        name=label,
        value=numeric_val if numeric_val is not None else raw.value,
        unit=(raw.unit or "").strip() or None,
        reference_range=ref,
        range_status=range_status,
        source_text=raw.source_text,
        readability=raw.readability,
        reliability=reliability,
        page_number=max(1, raw.page_number),
        bbox=raw.bbox,
    )
