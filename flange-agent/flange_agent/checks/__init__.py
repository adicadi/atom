"""Deterministic design tests. All numbers come from here, never from the model."""
from __future__ import annotations

from ..spec import normalize
from . import bolts, conformance, cost, geometry, material, plate
from .base import CheckResult

CHECKS = {
    "standard_conformance": conformance.run,
    "plate_thickness": plate.run,
    "bolt_load": bolts.run,
    "geometry_rules": geometry.run,
    "material_check": material.run,
    "cost": cost.run,
}

SAFETY_CRITICAL = ("dn", "design_pressure_bar", "design_temperature_c", "medium")


def intake_consistency(spec: dict, intake: dict | None) -> CheckResult:
    """The model must not silently change user-confirmed safety-critical inputs."""
    r = CheckResult("intake_consistency")
    if not intake:
        r.applicable = False
        return r
    for key in SAFETY_CRITICAL + ("quantity",):
        want = intake.get(key)
        if want is None:
            continue
        got = spec.get(key)
        if key == "medium":
            r.check(key, str(got).strip().lower(), [str(want).strip().lower()], comparison="in", fix_hint=f"Spec medium must equal the confirmed intake medium '{want}'.")
        elif key == "design_pressure_bar":
            r.check(key, got, float(want), "bar", ">=", f"Design pressure may not be lowered below the confirmed {want} bar.")
        elif key == "design_temperature_c":
            r.check(key, got, float(want), "°C", ">=", f"Design temperature may not be lowered below the confirmed {want} °C.")
        else:
            r.check(key, got, want, "", "==", f"Spec {key} must equal the confirmed intake value {want}.")
    if intake.get("material_preference") and spec.get("material") and str(intake["material_preference"]).upper() != str(spec["material"]).upper():
        r.notes.append(f"Material changed from customer preference {intake['material_preference']} to {spec['material']} - explain why in the summary.")
    return r


def run_all(spec: dict, intake: dict | None = None, only: list[str] | None = None) -> dict:
    s, errors = normalize(spec)
    if errors:
        return {
            "spec": s,
            "all_passed": False,
            "structural_errors": errors,
            "results": [],
            "feedback": [{"test": "spec_schema", "measured": e, "limit": "valid spec", "fix_hint": "Provide the field; see get_spec_template."} for e in errors],
            "requires_human": [],
        }
    results = []
    names = only or list(CHECKS)
    for name in names:
        try:
            res = CHECKS[name](s)
        except Exception as exc:  # a crash is a failure, never a pass
            res = CheckResult(name)
            res.fail("execution", f"{type(exc).__name__}: {exc}", "Check spec field types/values; see get_spec_template.")
        results.append(res)
    if not only:
        results.append(intake_consistency(s, intake))
    out = [r.to_dict() for r in results]
    feedback = [f for r in out for f in r["feedback"] if f["severity"] == "error"]
    warnings = [f for r in out for f in r["feedback"] if f["severity"] == "warning"]
    return {
        "spec": s,
        "all_passed": all(r["passed"] for r in out),
        "structural_errors": [],
        "results": out,
        "summary": {r["test"]: r["status"] for r in out},
        "feedback": feedback,
        "warnings": warnings,
        "requires_human": [h for r in out for h in r["requires_human"]],
    }
