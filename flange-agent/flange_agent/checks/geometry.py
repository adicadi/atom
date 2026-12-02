"""d. geometry_rules: hole-to-edge distance, ISO 273 clearance, ligaments, stock, machines."""
from __future__ import annotations

import math

from .. import company, standards
from .base import CheckResult


def _holes(circle: float, count: int, dia: float, offset_deg: float, label: str) -> list[dict]:
    r = circle / 2.0
    return [
        {
            "label": label,
            "x": r * math.cos(math.radians(offset_deg + i * 360.0 / count)),
            "y": r * math.sin(math.radians(offset_deg + i * 360.0 / count)),
            "d": dia,
        }
        for i in range(count)
    ]


def hole_layout(s: dict) -> list[dict]:
    # EN 1092-1 holes straddle the centre lines: first hole at 180/n.
    holes = _holes(float(s["bolt_circle_mm"]), int(s["bolt_hole_count"]), float(s["bolt_hole_diameter_mm"]), 180.0 / int(s["bolt_hole_count"]), "primary")
    ap = s.get("adapter_pattern")
    if ap:
        holes += _holes(
            float(ap["bolt_circle_mm"]),
            int(ap["bolt_hole_count"]),
            float(ap["bolt_hole_diameter_mm"]),
            180.0 / int(ap["bolt_hole_count"]) + float(ap.get("angular_offset_deg") or 0.0),
            "adapter",
        )
    return holes


def _hole_fit(r: CheckResult, label: str, bolt: str, hole: float) -> None:
    fit = standards.clearance_hole(bolt)
    if not fit:
        r.fail(f"{label}_hole_fit", f"no clearance data for bolt {bolt!r}", f"Use a bolt from {standards.bolt_sizes()}.")
        return
    r.check(
        f"{label}_hole_min_clearance",
        hole,
        fit["fine"],
        "mm",
        ">=",
        f"Hole {hole} mm is tighter than {fit['basis']} fine ({fit['fine']} mm) for {bolt}; use {fit['medium']} mm (medium).",
    )
    r.check(
        f"{label}_hole_max_clearance",
        hole,
        fit["coarse"],
        "mm",
        "<=",
        f"Hole {hole} mm exceeds {fit['basis']} coarse ({fit['coarse']} mm) for {bolt}; use {fit['medium']} mm, or a larger bolt.",
    )
    r.sources.append(fit["source"])


def run(s: dict) -> CheckResult:
    r = CheckResult("geometry_rules")
    rules = company.rules()["geometry"]
    D = float(s["outer_diameter_mm"])
    holes = hole_layout(s)

    # hole to outer edge
    for label in sorted({h["label"] for h in holes}):
        hs = [h for h in holes if h["label"] == label]
        dia = hs[0]["d"]
        edge = D / 2.0 - math.hypot(hs[0]["x"], hs[0]["y"]) - dia / 2.0
        limit = max(rules["min_edge_ligament_factor"] * dia, rules["min_edge_ligament_mm"])
        r.check(
            f"{label}_hole_to_edge",
            edge,
            limit,
            "mm",
            ">=",
            f"Increase outer_diameter_mm to >= {math.ceil(D + 2 * (limit - edge))} mm, or reduce hole diameter.",
        )

    # ligament between any two holes (covers adapter double patterns)
    min_lig, pair = float("inf"), None
    for i, a in enumerate(holes):
        for b in holes[i + 1 :]:
            lig = math.hypot(a["x"] - b["x"], a["y"] - b["y"]) - (a["d"] + b["d"]) / 2.0
            if lig < min_lig:
                min_lig, pair = lig, (a["label"], b["label"], max(a["d"], b["d"]))
    if pair:
        limit = max(rules["min_hole_ligament_factor"] * pair[2], rules["min_hole_ligament_mm"])
        hint = (
            "Holes of the two patterns are too close: change adapter angular_offset_deg, or increase OD and move one bolt circle."
            if pair[0] != pair[1]
            else "Reduce hole count or increase the bolt circle / OD."
        )
        r.check("min_ligament_between_holes", min_lig, limit, "mm", ">=", hint)
        r.details["min_ligament_pair"] = f"{pair[0]}-{pair[1]}"

    # raised face and gasket must stay inside the hole circle
    face = s.get("sealing_face") or {}
    inner_tangent = min(math.hypot(h["x"], h["y"]) * 2 - h["d"] for h in holes)
    rf = face.get("raised_face_diameter_mm")
    if rf and float(face.get("raised_face_height_mm") or 0) > 0:
        r.check(
            "raised_face_clear_of_holes",
            (inner_tangent - float(rf)) / 2.0,
            rules["min_raised_face_to_hole_mm"],
            "mm",
            ">=",
            "Reduce raised_face_diameter_mm or increase the bolt circle.",
        )
    r.check(
        "gasket_inside_hole_circle",
        inner_tangent,
        float(s["gasket"]["outer_diameter_mm"]),
        "mm",
        ">=",
        "Gasket OD overlaps bolt holes; use the EN 1514-1 IBC gasket for this DN/PN.",
    )

    # ISO 273 clearance holes
    _hole_fit(r, "primary", s["bolt_size"], float(s["bolt_hole_diameter_mm"]))
    if s.get("adapter_pattern"):
        _hole_fit(r, "adapter", s["adapter_pattern"]["bolt_size"], float(s["adapter_pattern"]["bolt_hole_diameter_mm"]))

    # stock plate available in grade and thickness
    stock_t_min = float(s["thickness_mm"]) + 2 * rules["machining_allowance_per_face_mm"]
    blank = D + rules["cutting_allowance_on_diameter_mm"]
    stock = company.stock_for(s["material"], stock_t_min, blank)
    grade_rows = [row for row in company.plate_stock() if company.normalize_grade(row["grade"]) == company.normalize_grade(s["material"])]
    available = sorted({row["thickness_mm"] for row in grade_rows if (row.get("qty_plates") or 0) > 0})
    chosen = stock[0] if stock else None
    max_finish = [t - 2 * rules["machining_allowance_per_face_mm"] for t in available]
    r.check(
        "stock_plate_thickness",
        chosen["thickness_mm"] if chosen else 0.0,
        stock_t_min,
        "mm",
        ">=",
        (
            f"No {s['material']} plate >= {stock_t_min:.1f} mm (finished {s['thickness_mm']} + 2x{rules['machining_allowance_per_face_mm']} mm machining) "
            f"and >= {blank:.0f} mm wide in stock. In-stock thicknesses: {available or 'none'} "
            f"(max finished thickness {max(max_finish) if max_finish else 0:.1f} mm). Choose another material or source plate from suppliers.csv."
        ),
    )
    if chosen:
        r.details["stock_selected"] = f"{chosen['stock_id']} {chosen['grade']} {chosen['thickness_mm']} mm ({chosen['qty_plates']} plates)"
        r.sources.append(company.uri("plate_stock.csv", f"stock_id={chosen['stock_id']}"))
    else:
        r.sources.append(company.uri("plate_stock.csv"))

    # machine envelope
    stainless = (company.get_material(s["material"]) or {}).get("family") == "stainless"
    lathe = company.machine("turning", D, float(s["thickness_mm"]), stainless)
    r.check(
        "machine_envelope_turning",
        D if lathe else float("inf"),
        float(lathe["max_diameter_mm"]) if lathe else 0.0,
        "mm",
        "<=",
        "No CNC lathe in machines.csv can turn this diameter/thickness; needs subcontracting (human decision).",
    )
    if lathe:
        r.details["lathe"] = lathe["machine_id"]
    r.sources.append(company.uri("machines.csv"))

    if float(s.get("center_bore_diameter_mm") or 0) > 0:
        r.requires_human.append(
            "Centre bore present: UG-34 for unpierced covers does not apply; opening reinforcement (UG-39) must be checked by an engineer."
        )
    r.details["hole_count_total"] = len(holes)
    r.details["inner_hole_tangent_circle_mm"] = inner_tangent
    r.sources.append(company.uri("rules.yaml", "geometry"))
    return r
