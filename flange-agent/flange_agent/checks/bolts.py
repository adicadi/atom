"""c. bolt_load: pressure thrust + gasket load vs bolt count x stress area x allowable stress."""
from __future__ import annotations

from .. import company, standards
from .base import CheckResult
from .mechanics import bolt_allowable, bolt_loads


def _pattern_check(r: CheckResult, s: dict, label: str, loads: dict, n: int, size: str, cls: str) -> None:
    ba = bolt_allowable(size, cls, float(s["design_temperature_c"]))
    if "error" in ba:
        r.fail(f"{label}_bolt_data", ba["error"], f"Use a bolt size from {standards.bolt_sizes()} and a class from company rules.")
        return
    am = max(loads["Wm1_operating_N"] / ba["Sb_design_T_mpa"], loads["Wm2_seating_N"] / ba["Sa_ambient_mpa"])
    ab = n * ba["stress_area_mm2"]
    bigger = standards.next_bolt(size)
    hint = (
        f"Required bolt area {am:.0f} mm² > available {ab:.0f} mm². Increase bolt count (keep a multiple of 4), "
        f"use a larger bolt ({bigger or 'n/a'}) with matching holes, or a higher property class."
    )
    r.check(f"{label}_bolt_area", ab, am, "mm²", ">=", hint)
    r.details[f"{label}_Am_required_mm2"] = am
    r.details[f"{label}_Ab_actual_mm2"] = ab
    r.details[f"{label}_Sb_design_T_mpa"] = ba["Sb_design_T_mpa"]
    r.details[f"{label}_bolt_stress_operating_mpa"] = loads["Wm1_operating_N"] / ab
    r.sources += ba["sources"]
    if ba.get("max_temp_c") is not None:
        r.check(
            f"{label}_bolt_class_temperature",
            float(s["design_temperature_c"]),
            float(ba["max_temp_c"]),
            "°C",
            "<=",
            f"Property class {cls} is limited to {ba['max_temp_c']} °C by company rules; use a high-temperature bolting grade.",
        )


def run(s: dict) -> CheckResult:
    r = CheckResult("bolt_load")
    loads = bolt_loads(s)
    if "error" in loads and "Wm1_operating_N" not in loads:
        r.fail("inputs", loads["error"], "Fix gasket type / dimensions.")
        return r
    r.details.update(
        {
            "G_mm": loads["G_mm"],
            "b_effective_mm": loads["b_effective_mm"],
            "gasket_m": loads["gasket_m"],
            "gasket_y_mpa": loads["gasket_y_mpa"],
            "H_pressure_thrust_N": loads["H_end_force_N"],
            "Hp_gasket_operating_N": loads["Hp_gasket_operating_N"],
            "Wm1_operating_N": loads["Wm1_operating_N"],
            "Wm2_seating_N": loads["Wm2_seating_N"],
        }
    )
    r.sources += [loads["gasket_factor_source"], company.uri("rules.yaml", "bolting")]
    _pattern_check(r, s, "primary", loads, int(s["bolt_hole_count"]), s["bolt_size"], s["bolt_property_class"])
    ap = s.get("adapter_pattern")
    if ap:
        _pattern_check(
            r, s, "adapter", loads, int(ap["bolt_hole_count"]), ap["bolt_size"], str(ap.get("bolt_property_class") or s["bolt_property_class"])
        )
        r.notes.append("Adapter pattern checked against the same gasket reaction (G, b, m, y) as the primary joint.")
    r.notes.append("Bolt loads per ASME VIII-1 Appendix 2 (Wm1 = H + Hp, Wm2 = pi*b*G*y). Allowable = Rp0.2 / company bolt safety factor.")
    return r
