"""f. cost: mass (disc minus holes) x price/kg + machining time x rate + certificate cost."""
from __future__ import annotations

import math

from .. import company
from .base import CheckResult
from .geometry import hole_layout


def mass_kg(s: dict, density: float) -> float:
    D = float(s["outer_diameter_mm"])
    t = float(s["thickness_mm"])
    area = math.pi / 4 * D**2
    area -= sum(math.pi / 4 * h["d"] ** 2 for h in hole_layout(s))
    bore = float(s.get("center_bore_diameter_mm") or 0)
    area -= math.pi / 4 * bore**2
    face = s.get("sealing_face") or {}
    rf, fh = face.get("raised_face_diameter_mm"), float(face.get("raised_face_height_mm") or 0)
    if rf and fh:  # material turned away outside the raised face
        area_ring = math.pi / 4 * (D**2 - float(rf) ** 2)
        return (area * t - area_ring * fh) * density * 1e-9
    return area * t * density * 1e-9


def machining_minutes(s: dict, stainless: bool, qty: int) -> tuple[list[dict], list[str]]:
    rules = company.rules()
    g = rules["geometry"]
    D = float(s["outer_diameter_mm"])
    t = float(s["thickness_mm"])
    stock_t = t + 2 * g["machining_allowance_per_face_mm"]
    lines, missing = [], []

    cutter = company.machine("cutting", 0, stock_t, stainless)
    if cutter:
        speed = cutter["ref_speed_mm_per_min"] * cutter["ref_thickness_mm"] / max(stock_t, 1.0)
        if stainless:
            speed *= cutter.get("stainless_speed_factor") or 1.0
        perimeter = math.pi * (D + g["cutting_allowance_on_diameter_mm"])
        minutes = perimeter / speed + cutter["pierce_min"] + cutter["setup_min"] / qty
        lines.append({"op": "cut blank", "machine": cutter["machine_id"], "minutes": minutes, "rate": cutter["rate_eur_per_h"]})
    else:
        missing.append("cutting")

    lathe = company.machine("turning", D, t, stainless)
    if lathe:
        mrr = lathe["mrr_stainless_cm3_min" if stainless else "mrr_carbon_cm3_min"]
        face_vol = 2 * g["machining_allowance_per_face_mm"] * math.pi / 4 * D**2
        od_vol = math.pi * D * g["cutting_allowance_on_diameter_mm"] / 2 * stock_t
        face = s.get("sealing_face") or {}
        rf, fh = face.get("raised_face_diameter_mm"), float(face.get("raised_face_height_mm") or 0)
        rf_vol = math.pi / 4 * (D**2 - float(rf) ** 2) * fh if rf and fh else 0.0
        vol_cm3 = (face_vol + od_vol + rf_vol) / 1000.0
        minutes = vol_cm3 / mrr + lathe["handling_min"] + lathe["finish_pass_min"] + lathe["setup_min"] / qty
        lines.append({"op": "turn faces, OD, raised face, sealing finish", "machine": lathe["machine_id"], "minutes": minutes, "rate": lathe["rate_eur_per_h"], "removed_cm3": vol_cm3})
    else:
        missing.append("turning")

    drill = company.machine("drilling", D, t, stainless)
    if drill:
        feed = drill["feed_stainless_mm_min" if stainless else "feed_carbon_mm_min"]
        holes = hole_layout(s)
        minutes = sum((t + 5) / feed * (h["d"] / 18.0) + drill["per_hole_min"] for h in holes) + drill["handling_min"] + drill["setup_min"] / qty
        lines.append({"op": f"drill {len(holes)} holes + deburr", "machine": drill["machine_id"], "minutes": minutes, "rate": drill["rate_eur_per_h"]})
    else:
        missing.append("drilling")
    return lines, missing


def estimate(s: dict) -> dict:
    mat = company.get_material(s["material"])
    if not mat:
        return {"error": f"unknown material {s['material']}"}
    qty = max(int(s.get("quantity") or 1), 1)
    rules = company.rules()
    stainless = mat.get("family") == "stainless"
    m = mass_kg(s, float(mat["density_kg_m3"]))
    price = float(mat["price_eur_per_kg"])
    material_cost = m * price
    ops, missing = machining_minutes(s, stainless, qty)
    for op in ops:
        op["cost_eur"] = op["minutes"] / 60.0 * op["rate"]
    machining_cost = sum(op["cost_eur"] for op in ops)
    cert = rules["certificates"]["costs"].get(s.get("certificate", "EN 10204 3.1"), {"per_order_eur": 0, "per_piece_eur": 0})
    cert_per_piece = cert["per_order_eur"] / qty + cert["per_piece_eur"]
    unit = material_cost + machining_cost + cert_per_piece
    margin = rules["cost"]["sales_margin"]
    return {
        "currency": "EUR",
        "quantity": qty,
        "finished_mass_kg": m,
        "material_price_eur_per_kg": price,
        "material_price_source": company.uri("materials.csv", f"grade={mat['grade']}"),
        "material_cost_per_piece": material_cost,
        "machining_operations": ops,
        "machining_cost_per_piece": machining_cost,
        "certificate": s.get("certificate"),
        "certificate_cost_per_piece": cert_per_piece,
        "unit_cost": unit,
        "order_cost": unit * qty,
        "sales_margin": margin,
        "unit_price_quote": unit * (1 + margin),
        "order_price_quote": unit * (1 + margin) * qty,
        "missing_processes": missing,
    }


def run(s: dict) -> CheckResult:
    r = CheckResult("cost")
    est = estimate(s)
    if "error" in est:
        r.fail("inputs", est["error"], "Choose a material from materials.csv.")
        return r
    for p in est["missing_processes"]:
        r.fail(f"machine_for_{p}", f"no machine for {p}", "Part exceeds machine envelope; subcontract (human decision) or change size/material.")
    r.details = {
        "finished_mass_kg": est["finished_mass_kg"],
        "material_cost_per_piece_eur": est["material_cost_per_piece"],
        "machining_cost_per_piece_eur": est["machining_cost_per_piece"],
        "certificate_cost_per_piece_eur": est["certificate_cost_per_piece"],
        "unit_cost_eur": est["unit_cost"],
        "order_cost_eur": est["order_cost"],
        "unit_price_quote_eur": est["unit_price_quote"],
    }
    r.details["breakdown"] = est  # full structure for the report
    max_unit = company.rules()["cost"].get("max_unit_cost_eur_without_approval")
    if max_unit:
        r.check("unit_cost_within_approval_limit", est["unit_cost"], float(max_unit), "EUR", "<=", "Unit cost above sales approval limit; flag for human approval or reduce mass.", warn_only=True)
    r.sources += [est["material_price_source"], company.uri("machines.csv"), company.uri("rules.yaml", "certificates"), company.uri("rules.yaml", "cost")]
    r.notes.append("Material priced on finished mass (disc minus holes, minus turned raised-face ring) per request formula; blank offcuts not charged.")
    return r
