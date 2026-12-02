"""a. standard_conformance: compare with the EN 1092-1 Type 05 table row (DN/PN)."""
from __future__ import annotations

from .. import standards
from ..facts import LICENSED_STANDARD_FLAG
from .base import CheckResult


def run(s: dict) -> CheckResult:
    r = CheckResult("standard_conformance")
    basis = str(s.get("standard_basis") or "").lower()
    custom = "custom" in basis or s.get("flange_type") == "cover" and "1092" not in basis
    pn = s.get("pn")
    row = standards.en1092_row(int(s["dn"]), int(pn)) if pn else None
    if pn is None:
        r.fail("pn_given", "no PN class in spec", "Set pn to the EN 1092-1 PN class to mate with (smallest PN >= design pressure in bar, checked at temperature).")
        return r
    if not row:
        r.fail(
            "table_row_available",
            f"DN{s['dn']} PN{pn} not in table",
            f"No curated EN 1092-1 row for DN{s['dn']} PN{pn}. Available: {standards.en1092_available()}. Use a listed DN/PN or mark standard_basis 'custom' (needs human).",
        )
        r.requires_human.append(f"DN{s['dn']} PN{pn} outside curated table; dimensions must be taken from the licensed standard.")
        return r

    r.sources += row["sources"]
    r.notes.append(f"Table values transcribed from public tables - {LICENSED_STANDARD_FLAG}.")
    # custom and adapter designs only get warnings for D / C / face deviations
    sev = custom or bool(s.get("adapter_pattern"))

    r.check("design_pressure_vs_PN", float(s["design_pressure_bar"]), float(pn), "bar", "<=", f"Design pressure exceeds PN{pn}; choose a higher PN class.")
    r.notes.append("EN 1092-1 pressure/temperature ratings (material groups) are not applied here; strength at temperature is verified by plate_thickness and bolt_load.")

    # mating-critical dimensions must match exactly
    mating = [
        ("bolt_circle_K", float(s["bolt_circle_mm"]), row["K"], "mm", "bolt_circle_mm"),
        ("bolt_hole_count_n", int(s["bolt_hole_count"]), row["n"], "", "bolt_hole_count"),
        ("bolt_hole_diameter_L", float(s["bolt_hole_diameter_mm"]), row["L"], "mm", "bolt_hole_diameter_mm"),
    ]
    for name, measured, limit, unit, field in mating:
        r.check(name, measured, limit, unit, "==", f"Set {field} = {limit} to mate with EN 1092-1 DN{s['dn']} PN{pn}.", warn_only=False)
    r.check("bolt_size", standards._bolt_key(s["bolt_size"]), [row["bolt"]], comparison="in", fix_hint=f"Set bolt_size = {row['bolt']} (EN 1092-1 DN{s['dn']} PN{pn}).")

    # outer diameter: standard value, deviation allowed only for custom designs
    r.check("outer_diameter_D", float(s["outer_diameter_mm"]), row["D"], "mm", "==", f"Standard D is {row['D']} mm.", warn_only=sev)

    # thickness: never below the table value; thicker is a flagged deviation
    t_overall = float(s["thickness_mm"])
    t_std = row["C"]
    r.check("thickness_not_below_table_C", t_overall, t_std, "mm", ">=", f"Thickness below EN 1092-1 Type 05 C = {t_std} mm; use >= {t_std} mm.", warn_only=sev)
    if t_overall > t_std:
        r.notes.append(f"Thickness {t_overall} mm exceeds table C = {t_std} mm (deviation, acceptable if driven by calculation or stock).")
    r.details["table_row"] = {k: row[k] for k in ("D", "K", "L", "n", "bolt", "C", "d1", "f1")}

    face = s.get("sealing_face") or {}
    if str(face.get("form", "B1")).upper().startswith("B") and row.get("d1"):
        r.check("raised_face_d1", float(face.get("raised_face_diameter_mm") or 0), row["d1"], "mm", "==", f"Set sealing_face.raised_face_diameter_mm = {row['d1']}.", warn_only=sev)
        if row.get("f1") is not None:
            r.check("raised_face_f1", float(face.get("raised_face_height_mm") or 0), row["f1"], "mm", "==", f"Set sealing_face.raised_face_height_mm = {row['f1']}.", warn_only=True)

    gasket = standards.en1514_ibc(int(s["dn"]), int(pn))
    if gasket:
        r.sources += gasket["sources"]
        g = s["gasket"]
        r.check("gasket_inner_diameter", float(g["inner_diameter_mm"]), gasket["d1"], "mm", "==", f"EN 1514-1 IBC inner diameter is {gasket['d1']} mm.", warn_only=True)
        r.check("gasket_outer_diameter", float(g["outer_diameter_mm"]), gasket["d2"], "mm", "==", f"EN 1514-1 IBC outer diameter is {gasket['d2']} mm.", warn_only=True)
        r.details["gasket_row"] = gasket
    g = s["gasket"]
    r.check(
        "gasket_thickness_specified",
        float(g["thickness_mm"]) if isinstance(g.get("thickness_mm"), (int, float)) else 0.0,
        0.1,
        "mm",
        ">=",
        "Gasket thickness missing - needed for the purchase order / BOM (not used in the flange strength checks).",
        warn_only=True,
    )
    if "spiral" in str(g.get("type", "")):
        r.check(
            "spiral_wound_dimensions_verified",
            "EN 1514-1 IBC envelope only",
            ["EN 1514-2 table"],
            comparison="in",
            fix_hint="Spiral-wound gasket sizes (EN 1514-2: sealing element, guide ring, thickness) are not in the curated tables; take them from the gasket supplier datasheet.",
            warn_only=True,
        )

    ap = s.get("adapter_pattern")
    if ap:
        arow = standards.asme_row_from_text(str(ap.get("standard", "")))
        if not arow:
            r.check("adapter_standard_known", str(ap.get("standard")), standards.asme_available(), comparison="in", fix_hint="Name the adapter pattern like 'ASME B16.5 Class 150 NPS 4'.")
        else:
            r.sources += arow["sources"]
            r.details["adapter_row"] = {k: arow[k] for k in ("OD", "BC", "n", "hole", "bolt")}
            r.check("adapter_bolt_circle", float(ap["bolt_circle_mm"]), arow["BC"], "mm", "==", f"Set adapter_pattern.bolt_circle_mm = {arow['BC']}.")
            r.check("adapter_hole_count", int(ap["bolt_hole_count"]), arow["n"], "", "==", f"Set adapter_pattern.bolt_hole_count = {arow['n']}.")
            r.check("adapter_hole_diameter", float(ap["bolt_hole_diameter_mm"]), arow["hole"], "mm", "==", f"Set adapter_pattern.bolt_hole_diameter_mm = {arow['hole']}.")
            r.check("adapter_bolt_size", standards._bolt_key(ap["bolt_size"]), [standards._bolt_key(arow["bolt"])], comparison="in", fix_hint=f"Set adapter_pattern.bolt_size = {arow['bolt']}.")
            r.check(
                "adapter_outer_diameter",
                float(s["outer_diameter_mm"]),
                arow["OD"],
                "mm",
                ">=",
                f"OD must be >= mating ASME OD {arow['OD']} mm to cover the gasket/bolting of the mating flange.",
                warn_only=True,
            )
    if custom:
        r.notes.append("standard_basis is custom: dimensional deviations are reported as warnings; mating pattern still enforced.")
    return r
