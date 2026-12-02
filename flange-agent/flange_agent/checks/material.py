"""e. material_check: grade allowed for medium/temperature, in stock, certificate available."""
from __future__ import annotations

from .. import company, standards
from .base import CheckResult

CERT_RANK = {"EN 10204 2.1": 1, "EN 10204 2.2": 2, "EN 10204 3.1": 3, "EN 10204 3.2": 4}


def _cert_key(text: str) -> str:
    t = (text or "").replace(" ", "")
    for key in CERT_RANK:
        if key.split()[-1] in t:
            return key
    return text or ""


def run(s: dict) -> CheckResult:
    r = CheckResult("material_check")
    rules = company.rules()
    mat = company.get_material(s["material"])
    if not mat:
        grades = [m["grade"] for m in company.materials()]
        r.fail("material_known", f"{s['material']} not in company material list", f"Choose one of {grades}.")
        return r
    grade = mat["grade"]
    r.sources.append(company.uri("materials.csv", f"grade={grade}"))
    T = float(s["design_temperature_c"])
    P = float(s["design_pressure_bar"])

    medium_key, mrule = company.medium_rule(s["medium"])
    if not mrule:
        r.fail(
            "medium_known",
            f"medium '{s['medium']}' not covered by company rules",
            "Medium not in rules.yaml media list - ask the user to classify it (fluid group, corrosivity) or escalate to a materials engineer.",
        )
        r.requires_human.append(f"Unknown medium '{s['medium']}' - material selection needs a human.")
    else:
        r.details["medium_class"] = medium_key
        r.details["fluid_group"] = mrule["fluid_group"]
        r.sources.append(company.uri("rules.yaml", f"media.{medium_key}"))
        allowed = mrule["allowed_materials"]
        r.check(
            "grade_allowed_for_medium",
            grade,
            list(allowed),
            comparison="in",
            fix_hint=f"{grade} is not allowed for {medium_key}. Allowed: {list(allowed)}.",
        )
        cap = (allowed.get(grade) or {}).get("max_temp_c") if isinstance(allowed, dict) else None
        if cap is not None:
            r.check(
                "medium_specific_temperature_cap",
                T,
                float(cap),
                "°C",
                "<=",
                f"{grade} in {medium_key} is limited to {cap} °C by company rules; choose {[g for g in allowed if g != grade]}.",
            )
        family = mat.get("family", "carbon")
        ca_min = float(mrule["corrosion_allowance_mm"].get(family, 0.0))
        r.check(
            "corrosion_allowance",
            float(s["corrosion_allowance_mm"]),
            ca_min,
            "mm",
            ">=",
            f"Company rule: corrosion allowance >= {ca_min} mm for {family} steel in {medium_key}.",
        )
        gasket_ok = mrule.get("allowed_gaskets")
        if gasket_ok:
            r.check(
                "gasket_allowed_for_medium",
                s["gasket"]["type"],
                list(gasket_ok),
                comparison="in",
                fix_hint=f"Gasket {s['gasket']['type']} not allowed for {medium_key}; use one of {gasket_ok}.",
            )

    r.check("temperature_min", T, float(mat["temp_min_c"]), "°C", ">=", f"{grade} minimum design temperature is {mat['temp_min_c']} °C; choose an impact-tested or austenitic grade.")
    r.check("temperature_max", T, float(mat["temp_max_c"]), "°C", "<=", f"{grade} maximum design temperature is {mat['temp_max_c']} °C; choose a creep-resistant grade (e.g. 16Mo3) or stainless.")

    restriction = (rules.get("material_restrictions") or {}).get(grade)
    if restriction:
        r.sources.append(company.uri("rules.yaml", f"material_restrictions.{grade}"))
        if "max_pressure_bar" in restriction:
            r.check("restricted_grade_pressure", P, float(restriction["max_pressure_bar"]), "bar", "<=", f"{grade}: {restriction.get('note', 'restricted grade')}")
        if "max_temp_c" in restriction:
            r.check("restricted_grade_temperature", T, float(restriction["max_temp_c"]), "°C", "<=", f"{grade}: {restriction.get('note', 'restricted grade')}")
        if restriction.get("fluid_group_1_allowed") is False and mrule and mrule["fluid_group"] == 1:
            r.fail("restricted_grade_fluid_group", f"{grade} not allowed for fluid group 1", restriction.get("note", ""))

    gf = (rules.get("gaskets") or {}).get(s["gasket"]["type"])
    if not standards.gasket_factor(s["gasket"]["type"]):
        r.fail("gasket_type_known", f"unknown gasket type {s['gasket']['type']!r}", f"Use one of {standards.gasket_types()}.")
    if gf and gf.get("max_temp_c") is not None:
        r.check(
            "gasket_temperature",
            T,
            float(gf["max_temp_c"]),
            "°C",
            "<=",
            f"Gasket {s['gasket']['type']} limited to {gf['max_temp_c']} °C; use spiral_wound_ss_graphite or metal jacketed.",
        )

    # stock (any thickness) and certificate
    in_stock = [row for row in company.plate_stock() if company.normalize_grade(row["grade"]) == company.normalize_grade(grade) and (row.get("qty_plates") or 0) > 0]
    supplier_rows = [row for row in company.suppliers() if company.normalize_grade(str(row.get("spec", ""))) .startswith(company.normalize_grade(grade))]
    r.check(
        "grade_in_stock",
        len(in_stock),
        1,
        "plates",
        ">=",
        f"{grade} not in stock; supplier options: {[row['item_id'] for row in supplier_rows] or 'none'} (lead time applies).",
    )
    required = _cert_key(s.get("certificate", "EN 10204 3.1"))
    pol = rules["certificates"]
    mandatory = pol["default_required"]
    if (mrule and mrule["fluid_group"] == 1) or P > pol["pressure_threshold_bar_for_3_1"]:
        mandatory = "EN 10204 3.1"
    r.check(
        "certificate_grade_sufficient",
        CERT_RANK.get(required, 0),
        CERT_RANK[mandatory],
        "rank",
        ">=",
        f"Company rule requires at least {mandatory} for this duty.",
    )
    stock_with_cert = [row for row in in_stock if CERT_RANK.get(_cert_key(str(row.get("certificate", ""))), 0) >= CERT_RANK.get(required, 3)]
    r.check(
        "certificate_available_in_stock",
        len(stock_with_cert),
        1,
        "plates",
        ">=",
        f"No {grade} stock with {required} certificate; source certified plate from suppliers.csv.",
    )
    r.check(
        "certificate_available_for_grade",
        1 if mat.get("cert_3_1_available") else 0,
        1 if CERT_RANK.get(required, 3) >= 3 else 0,
        "",
        ">=",
        f"{required} not obtainable for {grade} from our mills; choose another grade.",
    )
    r.sources += [company.uri("plate_stock.csv"), company.uri("rules.yaml", "certificates")]
    return r
