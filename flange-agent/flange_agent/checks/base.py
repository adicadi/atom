"""Shared result structure for all deterministic checks."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def _round(v: Any, nd: int = 3) -> Any:
    return round(v, nd) if isinstance(v, float) else v


@dataclass
class CheckResult:
    test: str
    items: list[dict] = field(default_factory=list)
    feedback: list[dict] = field(default_factory=list)
    details: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    requires_human: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    applicable: bool = True

    def check(
        self,
        name: str,
        measured: float | str | None,
        limit: float | str | None,
        unit: str = "",
        comparison: str = ">=",
        fix_hint: str = "",
        warn_only: bool = False,
    ) -> bool:
        """Record one comparison. comparison is how measured must relate to limit."""
        if measured is None or limit is None:
            passed = False
            margin = None
        elif comparison == ">=":
            passed = measured >= limit - 1e-9
            margin = (measured - limit) / abs(limit) * 100 if limit else None
        elif comparison == "<=":
            passed = measured <= limit + 1e-9
            margin = (limit - measured) / abs(limit) * 100 if limit else None
        elif comparison == "==":
            passed = (abs(measured - limit) < 1e-6) if isinstance(measured, (int, float)) and isinstance(limit, (int, float)) else measured == limit
            margin = 0.0 if passed else None
        elif comparison == "in":
            passed = measured in limit  # type: ignore[operator]
            margin = None
        else:
            raise ValueError(comparison)
        item = {
            "name": name,
            "measured": _round(measured),
            "limit": _round(limit) if not isinstance(limit, (list, tuple, set)) else list(limit),
            "unit": unit,
            "comparison": comparison,
            "passed": bool(passed),
            "severity": "warning" if warn_only else "error",
            "margin_pct": _round(margin, 1) if margin is not None else None,
        }
        self.items.append(item)
        if not passed:
            self.feedback.append(
                {
                    "test": f"{self.test}.{name}",
                    "measured": item["measured"],
                    "limit": item["limit"],
                    "unit": unit,
                    "comparison": comparison,
                    "severity": item["severity"],
                    "fix_hint": fix_hint,
                }
            )
        return bool(passed)

    def fail(self, name: str, message: str, fix_hint: str) -> None:
        self.check(name, message, "valid", comparison="==", fix_hint=fix_hint)

    @property
    def passed(self) -> bool:
        return all(i["passed"] for i in self.items if i["severity"] == "error")

    @property
    def status(self) -> str:
        if not self.applicable:
            return "n/a"
        if not self.passed:
            return "fail"
        if any(not i["passed"] for i in self.items) or self.requires_human:
            return "warn"
        return "pass"

    def to_dict(self) -> dict:
        return {
            "test": self.test,
            "status": self.status,
            "passed": self.passed,
            "items": self.items,
            "feedback": self.feedback,
            "details": {k: _round(v) for k, v in self.details.items()},
            "notes": self.notes,
            "requires_human": self.requires_human,
            "sources": sorted(set(self.sources)),
        }
