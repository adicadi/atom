"""Intake validation: never guess safety-critical inputs."""
from __future__ import annotations

from . import company, standards
from .spec import _to_float

PN_SERIES = (6, 10, 16, 25, 40, 63, 100)
INTAKE_FIELDS = {
    "flange_type": "blind | cover | adapter",
    "dn": "nominal size DN (EN 1092-1)",
    "pn": "PN class, if given",
    "design_pressure_bar": "design pressure in bar(g)",
    "design_temperature_c": "design temperature in °C (max; give min too if below -10 °C)",
    "min_temperature_c": "optional minimum design temperature in °C",
    "medium": "fluid in the line",
    "material_preference": "optional preferred grade",
    "quantity": "pieces",
    "mating_standard": "e.g. EN 1092-1 PN16, or ASME B16.5 Class 150 NPS 4 for adapters",
    "special_features": "object: adapter_bolt_pattern, corrosion_allowance_mm, centre bore, coating, ...",
    "input_source": "text | image | sketch",
    "image_extracted_fields": "list of fields read from an image/sketch (to be confirmed by the user)",
    "uncertain_fields": "fields you inferred or could not read clearly (cut off, blurred, implied) - safety-critical ones are asked back",
}
SAFETY_CRITICAL_FIELDS = ("dn", "pn", "design_pressure_bar", "design_temperature_c", "medium")


def validate(fields: dict) -> dict:
    f = dict(fields or {})
    for k in ("dn", "pn", "design_pressure_bar", "design_temperature_c", "min_temperature_c", "quantity"):
        if f.get(k) is not None:
            f[k] = _to_float(f[k])
            if isinstance(f[k], float) and f[k].is_integer() and k in ("dn", "pn", "quantity"):
                f[k] = int(f[k])
    questions: list[dict] = []
    assumptions: list[str] = []
    suggestions: dict = {}

    if f.get("dn") is None:
        questions.append({"field": "dn", "question": "What nominal size (DN) is the pipe/flange?"})
    elif int(f["dn"]) not in standards.DN_SERIES:
        questions.append({"field": "dn", "question": f"DN{f['dn']} is not a standard EN 1092-1 size ({standards.DN_SERIES}). Please confirm the DN or give the mating flange dimensions."})

    if f.get("design_pressure_bar") is None and f.get("pn") is None:
        questions.append({"field": "design_pressure_bar", "question": "What is the design pressure (bar g) - or the PN class of the mating flange?"})
    elif f.get("design_pressure_bar") is None:
        f["design_pressure_bar"] = float(f["pn"])
        assumptions.append(f"Design pressure taken as the PN rating: {f['pn']} bar (PN{f['pn']} at 20 °C) - stated PN used as pressure basis, not a guess.")
    if f.get("pn") is None and f.get("design_pressure_bar") is not None:
        pn = next((p for p in PN_SERIES if p >= f["design_pressure_bar"]), None)
        suggestions["pn"] = pn
        if pn is None:
            questions.append({"field": "design_pressure_bar", "question": f"{f['design_pressure_bar']} bar is above PN100 - out of scope for this agent. Confirm the pressure."})
    elif f.get("pn") is not None and f["pn"] not in PN_SERIES:
        questions.append({"field": "pn", "question": f"PN{f['pn']} is not a standard PN class {PN_SERIES}. Please confirm."})
    if f.get("pn") and f.get("design_pressure_bar") and f["design_pressure_bar"] > f["pn"]:
        questions.append({"field": "pn", "question": f"Design pressure {f['design_pressure_bar']} bar exceeds PN{f['pn']}. Should the PN class be raised, or is the pressure wrong?"})

    if f.get("design_temperature_c") is None:
        questions.append({"field": "design_temperature_c", "question": "What is the design temperature (max, °C)? Is there a minimum below -10 °C?"})
    elif not -200 <= f["design_temperature_c"] <= 600:
        questions.append({"field": "design_temperature_c", "question": f"{f['design_temperature_c']} °C is outside the agent's scope (-200..600 °C). Please confirm."})

    if not f.get("medium"):
        questions.append({"field": "medium", "question": "Which medium flows in the line (e.g. water, steam, compressed air, natural gas, seawater, oil)?"})
    else:
        key, rule = company.medium_rule(str(f["medium"]))
        if not rule:
            questions.append({"field": "medium", "question": f"Medium '{f['medium']}' is not in the company rule set. What is it chemically, is it hazardous (PED fluid group 1), and is it corrosive?"})
        else:
            suggestions["medium_class"] = key
            suggestions["fluid_group"] = rule["fluid_group"]
            suggestions["allowed_materials"] = list(rule["allowed_materials"])

    if f.get("quantity") is None:
        f["quantity"] = 1
        assumptions.append("Quantity not given - costing for 1 piece (not safety-critical).")
    if not f.get("flange_type"):
        f["flange_type"] = "blind"
        assumptions.append("Flange type not stated - assumed blind flange (EN 1092-1 Type 05).")
    sf = f.get("special_features") or {}
    if f.get("flange_type") == "adapter" and not (sf.get("adapter_bolt_pattern") or f.get("mating_standard")):
        questions.append({"field": "special_features.adapter_bolt_pattern", "question": "Adapter flange: which second bolt pattern / standard must it mate with (e.g. ASME B16.5 Class 150 NPS 4)?"})
    if f.get("material_preference") and not company.get_material(str(f["material_preference"])):
        assumptions.append(f"Preferred material {f['material_preference']} is not in the company list - nearest allowed grade will be proposed.")
    if f.get("image_extracted_fields"):
        assumptions.append(f"Fields read from image/sketch: {f['image_extracted_fields']} - echo them back to the user for confirmation.")

    for field in f.get("uncertain_fields") or []:
        key = str(field).split()[0].strip(",;:()")
        if key in SAFETY_CRITICAL_FIELDS and not any(q["field"] == key for q in questions):
            questions.append({"field": key, "question": f"Please confirm {key} = {f.get(key)!r} - it was inferred or not clearly readable in the input."})
    blocking = [q for q in questions]
    return {
        "intake": f,
        "complete": not blocking,
        "questions": blocking,
        "assumptions": assumptions,
        "suggestions": suggestions,
        "fields_doc": INTAKE_FIELDS,
    }
