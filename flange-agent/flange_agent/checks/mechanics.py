"""Shared mechanics: gasket reaction geometry, allowable stresses and bolt loads.

Method: ASME BPVC VIII-1 Appendix 2 gasket/bolt load definitions and UG-34
flat-cover formula (sketches j/k, C = 0.3). Units: mm, N, MPa.
"""
from __future__ import annotations

import math

from .. import company, standards
from ..spec import plate_thickness_behind_face


def gasket_geometry(s: dict) -> dict:
    g = s["gasket"]
    face = s.get("sealing_face") or {}
    od = float(g["outer_diameter_mm"])
    rf = face.get("raised_face_diameter_mm")
    if rf and float(face.get("raised_face_height_mm") or 0) > 0:
        od_contact = min(od, float(rf))
    else:
        od_contact = od
    id_contact = float(g["inner_diameter_mm"])
    n_width = (od_contact - id_contact) / 2.0
    b0 = n_width / 2.0  # facing sketch 1a: flat ring gasket on raised/flat face
    b = b0 if b0 <= 6.35 else 2.52 * math.sqrt(b0)  # 0.5*sqrt(b0[in]) expressed in mm
    G = (od_contact + id_contact) / 2.0 if b0 <= 6.35 else od_contact - 2.0 * b
    hG = (float(s["bolt_circle_mm"]) - G) / 2.0
    return {
        "gasket_contact_od_mm": od_contact,
        "gasket_contact_id_mm": id_contact,
        "gasket_contact_width_N_mm": n_width,
        "b0_mm": b0,
        "b_effective_mm": b,
        "G_mm": G,
        "hG_mm": hG,
    }


def plate_allowable(s: dict) -> dict:
    mat = company.get_material(s["material"])
    if not mat:
        return {"error": f"material {s['material']!r} not in company materials.csv"}
    sf = company.rules()["safety"]["plate_yield_safety_factor"]
    y_op, note_op = company.yield_at(mat, float(s["design_temperature_c"]))
    y_amb, note_amb = company.yield_at(mat, 20.0)
    return {
        "material": mat["grade"],
        "yield_design_T_mpa": y_op,
        "yield_design_T_basis": note_op,
        "yield_ambient_mpa": y_amb,
        "safety_factor": sf,
        "S_design_T_mpa": (y_op / sf) if y_op else None,
        "S_ambient_mpa": (y_amb / sf) if y_amb else None,
        "source": company.uri("materials.csv", f"grade={mat['grade']}"),
    }


def bolt_allowable(size: str, prop_class: str, temp_c: float) -> dict:
    rules = company.rules()["bolting"]
    classes = rules["property_classes"]
    cls = classes.get(str(prop_class)) or next((v for k, v in classes.items() if k.replace(" ", "").upper() in str(prop_class).replace(" ", "").upper()), None)
    props = standards.bolt(size)
    if not cls:
        return {"error": f"bolt property class {prop_class!r} not in company bolting rules"}
    if not props:
        return {"error": f"bolt size {size!r} not in bolt table"}
    nominal = props["nominal_d_mm"]
    rp = cls["rp02_mpa_d_le_16"] if nominal <= 16 else cls["rp02_mpa_d_gt_16"]
    derate = 1.0
    for t_lim, factor in sorted((float(k), v) for k, v in cls.get("temperature_derating", {}).items()):
        if temp_c > t_lim:
            derate = factor
    sf = rules["bolt_yield_safety_factor"]
    return {
        "size": props["size"],
        "property_class": str(prop_class),
        "stress_area_mm2": props["stress_area_mm2"],
        "rp02_mpa": rp,
        "temperature_derating": derate,
        "max_temp_c": cls.get("max_temp_c"),
        "safety_factor": sf,
        "Sb_design_T_mpa": rp * derate / sf,
        "Sa_ambient_mpa": rp / sf,
        "sources": [props["source"], company.uri("rules.yaml", "bolting.property_classes")],
    }


def bolt_loads(s: dict) -> dict:
    """Appendix 2 loads for the primary bolt pattern."""
    geo = gasket_geometry(s)
    gf = standards.gasket_factor(s["gasket"]["type"])
    if not gf:
        return {"error": f"unknown gasket type {s['gasket']['type']!r}; use one of {standards.gasket_types()}", **geo}
    P = float(s["design_pressure_bar"]) / 10.0  # MPa
    G, b = geo["G_mm"], geo["b_effective_mm"]
    H = math.pi / 4.0 * G**2 * P
    Hp = 2.0 * b * math.pi * G * gf["m"] * P
    Wm1 = H + Hp
    Wm2 = math.pi * b * G * gf["y_mpa"]
    ba = bolt_allowable(s["bolt_size"], s["bolt_property_class"], float(s["design_temperature_c"]))
    out = {
        **geo,
        "P_mpa": P,
        "gasket_m": gf["m"],
        "gasket_y_mpa": gf["y_mpa"],
        "gasket_factor_source": gf["source"],
        "H_end_force_N": H,
        "Hp_gasket_operating_N": Hp,
        "Wm1_operating_N": Wm1,
        "Wm2_seating_N": Wm2,
    }
    if "error" in ba:
        out["error"] = ba["error"]
        return out
    n = int(s["bolt_hole_count"])
    Am = max(Wm1 / ba["Sb_design_T_mpa"], Wm2 / ba["Sa_ambient_mpa"])
    Ab = n * ba["stress_area_mm2"]
    out.update(
        {
            "bolt": ba,
            "Am_required_mm2": Am,
            "Ab_actual_mm2": Ab,
            "W_seating_design_N": (Am + Ab) * ba["Sa_ambient_mpa"] / 2.0,
            "bolt_stress_operating_mpa": Wm1 / Ab,
            "bolt_stress_seating_mpa": Wm2 / Ab,
        }
    )
    return out


def ug34_thickness(s: dict) -> dict:
    loads = bolt_loads(s)
    allow = plate_allowable(s)
    if "error" in loads or "error" in allow:
        return {"error": loads.get("error") or allow.get("error"), **loads}
    if not allow["S_design_T_mpa"]:
        return {"error": allow["yield_design_T_basis"], **loads}
    C = company.rules()["safety"]["ug34_C_factor"]
    E = company.rules()["safety"]["joint_efficiency"]
    G, hG, P = loads["G_mm"], loads["hG_mm"], loads["P_mpa"]
    S_op, S_amb = allow["S_design_T_mpa"], allow["S_ambient_mpa"]
    t_op = G * math.sqrt(C * P / (S_op * E) + 1.9 * loads["Wm1_operating_N"] * hG / (S_op * E * G**3))
    t_seat = G * math.sqrt(1.9 * loads["W_seating_design_N"] * hG / (S_amb * E * G**3))
    ca = float(s["corrosion_allowance_mm"])
    t_req = max(t_op, t_seat) + ca
    return {
        **loads,
        "allowable": allow,
        "C_factor": C,
        "E_joint_efficiency": E,
        "t_operating_mm": t_op,
        "t_seating_mm": t_seat,
        "governing_case": "operating" if t_op >= t_seat else "gasket seating",
        "corrosion_allowance_mm": ca,
        "t_required_mm": t_req,
        "t_available_mm": plate_thickness_behind_face(s),
    }
