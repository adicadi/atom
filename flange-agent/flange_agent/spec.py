"""Design spec schema, normalisation and structural validation.

Convention: `thickness_mm` is the OVERALL finished thickness including the
raised face. Strength checks use the plate thickness behind the raised face
(thickness - raised_face_height), which is conservative.
"""
from __future__ import annotations

import copy
import re
from typing import Any

SPEC_TEMPLATE: dict[str, Any] = {
    "flange_type": "blind",  # blind | cover | adapter
    "standard_basis": "EN 1092-1 Type 05",  # or "custom"
    "dn": 100,
    "pn": 16,
    "design_pressure_bar": 16.0,
    "design_temperature_c": 120.0,
    "medium": "water",
    "material": "P265GH",
    "outer_diameter_mm": 220.0,
    "thickness_mm": 20.0,
    "bolt_circle_mm": 180.0,
    "bolt_hole_count": 8,
    "bolt_hole_diameter_mm": 18.0,
    "bolt_size": "M16",
    "bolt_property_class": "8.8",
    "sealing_face": {"form": "B1", "raised_face_diameter_mm": 158.0, "raised_face_height_mm": 2.0, "finish_ra_um": 6.3},
    "gasket": {
        "type": "fiber_sheet_2mm",
        "standard": "EN 1514-1 IBC",
        "inner_diameter_mm": 115.0,
        "outer_diameter_mm": 162.0,
        "thickness_mm": 2.0,
    },
    "corrosion_allowance_mm": 1.0,
    "center_bore_diameter_mm": 0.0,
    "adapter_pattern": None,
    "tolerances": {"general": "ISO 2768-mK", "bolt_circle_position_mm": 0.5, "thickness_mm": "+1.0/-0"},
    "finish": {"general_ra_um": 12.5, "coating": "none", "marking": "EN 1092-1 marking + heat no."},
    "certificate": "EN 10204 3.1",
    "quantity": 1,
}

ADAPTER_TEMPLATE = {
    "standard": "ASME B16.5 Class 150 NPS 4",
    "bolt_circle_mm": 190.5,
    "bolt_hole_count": 8,
    "bolt_hole_diameter_mm": 19.1,
    "bolt_size": "5/8-11UNC",
    "bolt_property_class": "ASTM A193 B7",
    "angular_offset_deg": 22.5,
}

REQUIRED_NUMBERS = [
    "dn",
    "design_pressure_bar",
    "design_temperature_c",
    "outer_diameter_mm",
    "thickness_mm",
    "bolt_circle_mm",
    "bolt_hole_count",
    "bolt_hole_diameter_mm",
    "corrosion_allowance_mm",
    "quantity",
]


def _to_float(value: Any) -> Any:
    if isinstance(value, (int, float)) or value is None:
        return value
    if isinstance(value, str):
        m = re.search(r"-?\d+(?:[.,]\d+)?", value)
        if m:
            return float(m.group(0).replace(",", "."))
    return value


def normalize_bolt(bolt: str) -> str:
    s = str(bolt or "").strip().upper().replace(" ", "")
    m = re.fullmatch(r"M(\d+)(?:X[\d.]+)?", s)
    if m:
        return f"M{int(m.group(1))}"
    return str(bolt or "").strip()


def normalize(spec: dict) -> tuple[dict, list[str]]:
    """Return (normalised spec, list of structural errors)."""
    errors: list[str] = []
    s = copy.deepcopy(spec or {})
    for key in REQUIRED_NUMBERS + ["pn"]:
        if key in s:
            s[key] = _to_float(s[key])
    for key in ("dn", "bolt_hole_count", "quantity"):
        if isinstance(s.get(key), float) and s[key].is_integer():
            s[key] = int(s[key])
    if s.get("pn") is not None and isinstance(s["pn"], float) and s["pn"].is_integer():
        s["pn"] = int(s["pn"])
    s["bolt_size"] = normalize_bolt(s.get("bolt_size", ""))
    s.setdefault("bolt_property_class", "8.8")
    s["bolt_property_class"] = str(s["bolt_property_class"])
    s.setdefault("flange_type", "blind")
    s.setdefault("standard_basis", "EN 1092-1 Type 05")
    s.setdefault("center_bore_diameter_mm", 0.0)
    s["center_bore_diameter_mm"] = _to_float(s.get("center_bore_diameter_mm") or 0.0)
    s.setdefault("adapter_pattern", None)
    s.setdefault("certificate", "EN 10204 3.1")

    face = s.setdefault("sealing_face", {})
    for k in ("raised_face_diameter_mm", "raised_face_height_mm", "finish_ra_um"):
        if k in face:
            face[k] = _to_float(face[k])
    face.setdefault("form", "B1")
    if face.get("form", "").upper() in ("A", "FF", "FLAT"):
        face["raised_face_height_mm"] = 0.0
        face.setdefault("raised_face_diameter_mm", None)

    gasket = s.setdefault("gasket", {})
    for k in ("inner_diameter_mm", "outer_diameter_mm", "thickness_mm"):
        if k in gasket:
            gasket[k] = _to_float(gasket[k])

    if s.get("adapter_pattern"):
        ap = s["adapter_pattern"]
        for k in ("bolt_circle_mm", "bolt_hole_count", "bolt_hole_diameter_mm", "angular_offset_deg"):
            if k in ap:
                ap[k] = _to_float(ap[k])
        if isinstance(ap.get("bolt_hole_count"), float):
            ap["bolt_hole_count"] = int(ap["bolt_hole_count"])
        ap["bolt_size"] = normalize_bolt(ap.get("bolt_size", ""))
        ap.setdefault("angular_offset_deg", 0.0)

    for key in REQUIRED_NUMBERS:
        if not isinstance(s.get(key), (int, float)):
            errors.append(f"missing or non-numeric field: {key}")
    if not s.get("material"):
        errors.append("missing field: material")
    if not s.get("medium"):
        errors.append("missing field: medium")
    if not s.get("bolt_size"):
        errors.append("missing field: bolt_size")
    if gasket.get("inner_diameter_mm") is None or gasket.get("outer_diameter_mm") is None:
        errors.append("missing gasket inner/outer diameter")
    if not gasket.get("type"):
        errors.append("missing gasket.type (see gasket factor keys)")
    if face.get("form", "B1").upper().startswith("B") and face.get("raised_face_diameter_mm") is None:
        errors.append("missing sealing_face.raised_face_diameter_mm")
    if not errors:
        if s["thickness_mm"] <= 0 or s["outer_diameter_mm"] <= 0:
            errors.append("thickness and outer diameter must be positive")
        if s["bolt_circle_mm"] >= s["outer_diameter_mm"]:
            errors.append("bolt circle must be smaller than outer diameter")
        if s["bolt_hole_count"] < 3:
            errors.append("bolt_hole_count must be >= 3")
    return s, errors


def plate_thickness_behind_face(s: dict) -> float:
    return float(s["thickness_mm"]) - float((s.get("sealing_face") or {}).get("raised_face_height_mm") or 0.0)


def diff(old: dict | None, new: dict, prefix: str = "") -> list[dict]:
    """Flat list of changed fields between two specs (for the iteration log)."""
    out: list[dict] = []
    old = old or {}
    for key in sorted(set(old) | set(new)):
        a, b = old.get(key), new.get(key)
        path = f"{prefix}{key}"
        if isinstance(a, dict) or isinstance(b, dict):
            out.extend(diff(a if isinstance(a, dict) else {}, b if isinstance(b, dict) else {}, f"{path}."))
        elif a != b:
            out.append({"field": path, "from": a, "to": b})
    return out
