"""Fact records: every number used by the agent carries its provenance."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

CONFIDENCE_LEVELS = ("high", "medium", "low")
LICENSED_STANDARD_FLAG = "verify against licensed standard"


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def make_fact(
    name: str,
    value: Any,
    unit: str,
    source_url: str,
    confidence: str = "medium",
    retrieved_at: str | None = None,
    note: str = "",
    origin: str = "web",
) -> dict:
    """Build a fact as {value, unit, source_url, retrieved_at, confidence} plus a name."""
    if confidence not in CONFIDENCE_LEVELS:
        raise ValueError(f"confidence must be one of {CONFIDENCE_LEVELS}")
    if not source_url:
        raise ValueError("every fact needs a source_url (use company_pack://... for company data)")
    fact = {
        "name": name,
        "value": value,
        "unit": unit,
        "source_url": source_url,
        "retrieved_at": retrieved_at or now_iso(),
        "confidence": confidence,
        "origin": origin,
    }
    if note:
        fact["note"] = note
    return fact
