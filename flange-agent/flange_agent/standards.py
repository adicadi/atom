"""Curated standard data from PUBLIC tables, each row cited.

Standards texts (EN 1092-1, EN 1514-1, ISO 273, ISO 898-1, ASME B16.5) are paywalled.
Values here are transcriptions of publicly available manufacturer/distributor tables;
every fact is flagged "verify against licensed standard".
"""
from __future__ import annotations

import re

from .facts import LICENSED_STANDARD_FLAG, make_fact

VERIFIED_ON = "2026-12-02T00:00:00+00:00"

DN_SERIES = (10, 15, 20, 25, 32, 40, 50, 65, 80, 100, 125, 150, 200, 250, 300, 350, 400, 450, 500, 600)

# --------------------------------------------------------------------------- sources
SRC = {
    "en1092": [],
    "en1514": [],
    "iso273": [],
    "iso898": [],
    "gasket_factors": [],
    "asme_b165": [],
}

# --------------------------------------------------------------------------- EN 1092-1 Type 05
# (dn, pn): D, K, L, n, bolt, C (Type 05 thickness), d1 (raised face B1), f1
EN1092: dict[tuple[int, int], dict] = {}

# --------------------------------------------------------------------------- EN 1514-1 IBC
# (dn, pn): d1 inner, d2 outer
EN1514_IBC: dict[tuple[int, int], dict] = {}

# --------------------------------------------------------------------------- ISO 273 / ISO 898-1
ISO273: dict[str, tuple[float, float, float]] = {}
METRIC_BOLTS: dict[str, dict] = {}

# Unified inch bolts (ASME B1.1 tensile stress area) for adapter patterns
INCH_BOLTS: dict[str, dict] = {}

# --------------------------------------------------------------------------- gasket factors (ASME VIII-1 Table 2-5.1 style)
GASKET_FACTORS: dict[str, dict] = {}

# --------------------------------------------------------------------------- ASME B16.5 bolt patterns
ASME_B165: dict[tuple[int, str], dict] = {}

from .standards_data import *  # noqa: E402,F401,F403  (populated, cited tables)


def _flag(note: str = "") -> str:
    return (note + "; " if note else "") + LICENSED_STANDARD_FLAG


def en1092_row(dn: int, pn: int) -> dict | None:
    row = EN1092.get((int(dn), int(pn)))
    if not row:
        return None
    return {**row, "dn": dn, "pn": pn, "sources": SRC["en1092"]}


def en1092_available() -> dict[int, list[int]]:
    out: dict[int, list[int]] = {}
    for dn, pn in sorted(EN1092):
        out.setdefault(pn, []).append(dn)
    return out


def en1514_ibc(dn: int, pn: int) -> dict | None:
    row = EN1514_IBC.get((int(dn), int(pn)))
    return {**row, "sources": SRC["en1514"]} if row else None


def _bolt_key(size: str) -> str:
    s = str(size or "").upper().replace(" ", "")
    m = re.fullmatch(r"M(\d+)(?:X.*)?", s)
    if m:
        return f"M{int(m.group(1))}"
    s = s.replace("UNC", "").replace("-", " ").replace("IN", "").strip()
    for key in sorted(INCH_BOLTS, key=len, reverse=True):
        if s.startswith(key.replace("-", " ").upper()):
            return key
    return str(size)


def bolt(size: str) -> dict | None:
    key = _bolt_key(size)
    if key in METRIC_BOLTS:
        return {**METRIC_BOLTS[key], "size": key, "source": SRC["iso898"][0] if SRC["iso898"] else "ISO 898-1"}
    if key in INCH_BOLTS:
        return {**INCH_BOLTS[key], "size": key, "source": INCH_BOLTS[key]["source"]}
    return None


def bolt_sizes() -> list[str]:
    return list(METRIC_BOLTS) + list(INCH_BOLTS)


def next_bolt(size: str) -> str | None:
    key = _bolt_key(size)
    order = list(METRIC_BOLTS) if key in METRIC_BOLTS else list(INCH_BOLTS)
    if key in order and order.index(key) + 1 < len(order):
        return order[order.index(key) + 1]
    return None


def clearance_hole(size: str) -> dict | None:
    key = _bolt_key(size)
    if key in ISO273:
        f, m, c = ISO273[key]
        return {"fine": f, "medium": m, "coarse": c, "basis": "ISO 273", "source": SRC["iso273"][0] if SRC["iso273"] else "ISO 273"}
    if key in INCH_BOLTS:
        d = INCH_BOLTS[key]["nominal_d_mm"]
        # ASME B16.5: bolt hole = bolt diameter + 1/8 in (3.2 mm)
        return {"fine": round(d + 1.6, 1), "medium": round(d + 3.2, 1), "coarse": round(d + 4.8, 1), "basis": "ASME B16.5 (bolt + 1/8 in)", "source": SRC["asme_b165"][0] if SRC["asme_b165"] else "ASME B16.5"}
    return None


def gasket_factor(gtype: str) -> dict | None:
    g = GASKET_FACTORS.get(str(gtype or ""))
    return {**g, "source": SRC["gasket_factors"][0] if SRC["gasket_factors"] else "ASME VIII-1 Table 2-5.1"} if g else None


def gasket_types() -> dict[str, str]:
    return {k: v["description"] for k, v in GASKET_FACTORS.items()}


def asme_row_from_text(text: str) -> dict | None:
    t = (text or "").upper().replace(" ", "")
    m_cls = re.search(r"(?:CLASS|CL)(\d{3,4})", t)
    m_nps = re.search(r"NPS(\d+)", t) or re.search(r"(\d+)(?:IN|\")", t)
    if not (m_cls and m_nps):
        return None
    row = ASME_B165.get((int(m_nps.group(1)), m_cls.group(1)))
    return {**row, "sources": SRC["asme_b165"]} if row else None


def asme_available() -> list[str]:
    return [f"ASME B16.5 Class {c} NPS {n}" for n, c in sorted(ASME_B165)]


def lookup(dn: int, pn: int, bolt_size: str | None = None) -> dict:
    row = en1092_row(dn, pn)
    gasket = en1514_ibc(dn, pn)
    out: dict = {
        "dn": dn,
        "pn": pn,
        "flag": LICENSED_STANDARD_FLAG,
        "en1092_type05": row,
        "en1514_ibc_gasket": gasket,
        "gasket_factors": {k: {kk: v[kk] for kk in ("m", "y_mpa", "description")} for k, v in GASKET_FACTORS.items()},
        "facts": [],
    }
    if not row:
        out["error"] = f"DN{dn} PN{pn} not in curated table. Available: {en1092_available()}. Use web_research for a public table and record_fact, and treat the design as custom (needs human sign-off)."
        return out
    b = bolt_size or row["bolt"]
    out["bolt"] = bolt(b)
    out["clearance_hole"] = clearance_hole(b)
    src = row["sources"][0] if row["sources"] else "EN 1092-1 public table"
    conf = row.get("confidence", "medium")
    for key, unit, label in (("D", "mm", "outer diameter D"), ("K", "mm", "bolt circle K"), ("L", "mm", "bolt hole L"), ("n", "", "number of bolts n"), ("bolt", "", "bolt size"), ("C", "mm", "Type 05 thickness C"), ("d1", "mm", "raised face d1"), ("f1", "mm", "raised face height f1")):
        if row.get(key) is not None:
            out["facts"].append(make_fact(f"EN 1092-1 DN{dn} PN{pn} {label}", row[key], unit, src, conf, VERIFIED_ON, _flag(), origin="table"))
    if gasket:
        gsrc = gasket["sources"][0] if gasket["sources"] else "EN 1514-1 public table"
        out["facts"].append(make_fact(f"EN 1514-1 IBC DN{dn} PN{pn} inner/outer diameter", [gasket["d1"], gasket["d2"]], "mm", gsrc, gasket.get("confidence", "medium"), VERIFIED_ON, _flag(), origin="table"))
    if out["bolt"]:
        out["facts"].append(make_fact(f"{out['bolt']['size']} tensile stress area", out["bolt"]["stress_area_mm2"], "mm²", out["bolt"]["source"], "high", VERIFIED_ON, _flag(), origin="table"))
    return out
