"""b. plate_thickness: flat cover check (ASME VIII-1 UG-34 style) + corrosion allowance."""
from __future__ import annotations

import math

from .. import company, standards
from .base import CheckResult
from .mechanics import ug34_thickness

FORMULA = "t_req = d*sqrt(C*P/(S*E) + 1.9*W*hG/(S*E*d^3)) + CA  (UG-34, d = G)"


def run(s: dict) -> CheckResult:
    r = CheckResult("plate_thickness")
    calc = ug34_thickness(s)
    if "error" in calc:
        r.fail("inputs", calc["error"], "Fix the material / gasket / bolt inputs so the calculation can run.")
        r.details = {k: v for k, v in calc.items() if not isinstance(v, dict)}
        return r
    t_req, t_av = calc["t_required_mm"], calc["t_available_mm"]
    face_h = t_av and (float(s["thickness_mm"]) - t_av)
    hint = (
        f"Increase thickness_mm to >= {math.ceil((t_req + face_h) * 2) / 2:.1f} mm overall "
        f"(plate behind raised face >= {t_req:.2f} mm), or choose a stronger material "
        f"(S at {s['design_temperature_c']} °C is {calc['allowable']['S_design_T_mpa']:.0f} MPa), "
        f"or reduce hG by moving the bolt circle inwards (custom design only)."
    )
    r.check("plate_thickness_behind_raised_face", t_av, t_req, "mm", ">=", hint)
    r.details = {
        "formula": FORMULA,
        "G_mm": calc["G_mm"],
        "hG_mm": calc["hG_mm"],
        "b_effective_mm": calc["b_effective_mm"],
        "P_mpa": calc["P_mpa"],
        "C": calc["C_factor"],
        "E": calc["E_joint_efficiency"],
        "S_design_T_mpa": calc["allowable"]["S_design_T_mpa"],
        "S_ambient_mpa": calc["allowable"]["S_ambient_mpa"],
        "yield_basis": calc["allowable"]["yield_design_T_basis"],
        "safety_factor_on_yield": calc["allowable"]["safety_factor"],
        "W_operating_N": calc["Wm1_operating_N"],
        "W_seating_N": calc["W_seating_design_N"],
        "t_operating_mm": calc["t_operating_mm"],
        "t_seating_mm": calc["t_seating_mm"],
        "governing_case": calc["governing_case"],
        "corrosion_allowance_mm": calc["corrosion_allowance_mm"],
        "t_required_mm": t_req,
        "t_available_mm": t_av,
    }
    r.sources += [calc["allowable"]["source"], calc["gasket_factor_source"], company.uri("rules.yaml", "safety")]
    mat = company.get_material(s["material"]) or {}
    if mat.get("family") == "carbon" and float(s["thickness_mm"]) > 40:
        r.check(
            "strength_data_thickness_band",
            float(s["thickness_mm"]),
            40.0,
            "mm",
            "<=",
            "Yield data in materials.csv is for 16 < t <= 40 mm; EN 10028-2 gives lower values above 40 mm - verify with mill certificate or use P355GH.",
            warn_only=True,
        )
    gf = standards.gasket_factor(s["gasket"]["type"]) or {}
    if gf.get("proxy"):
        r.notes.append(f"Gasket factors m={gf['m']}, y={gf['y_mpa']} MPa are a proxy ({gf['description']}); confirm with gasket manufacturer data.")
    r.notes.append("Plate thickness measured behind the raised face (overall thickness minus raised-face height) - conservative.")
    r.notes.append("UG-34 style screening calculation; final design verification to EN 13445-3 / EN 1591-1 or ASME VIII-1 by a qualified engineer.")
    return r
