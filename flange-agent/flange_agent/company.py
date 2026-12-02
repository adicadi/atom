"""Company pack access: structured lookups plus keyword search over all documents.

Company data is preferred over web data. Every hit carries a
company_pack:// URI so it can be cited like any other source.
"""
from __future__ import annotations

import csv
import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from . import config


def _pack() -> Path:
    return config.COMPANY_PACK


def _num(value: str) -> Any:
    if value is None:
        return None
    v = value.strip()
    if v == "":
        return None
    if v.lower() in ("yes", "true"):
        return True
    if v.lower() in ("no", "false"):
        return False
    try:
        return int(v)
    except ValueError:
        pass
    try:
        return float(v)
    except ValueError:
        return v


_TEXT_COLUMNS = {"grade", "aliases", "stock_id", "item_id", "machine_id", "heat_no", "spec", "certificate", "name", "source", "note"}


@lru_cache(maxsize=None)
def _csv(name: str) -> tuple[dict, ...]:
    path = _pack() / name
    with path.open(encoding="utf-8", newline="") as fh:
        rows = [
            {k.strip(): (v.strip() if k.strip() in _TEXT_COLUMNS and v is not None else _num(v)) for k, v in row.items() if k}
            for row in csv.DictReader(line for line in fh if not line.startswith("#"))
        ]
    return tuple(rows)


@lru_cache(maxsize=None)
def rules() -> dict:
    return yaml.safe_load((_pack() / "rules.yaml").read_text(encoding="utf-8"))


def materials() -> tuple[dict, ...]:
    return _csv("materials.csv")


def plate_stock() -> tuple[dict, ...]:
    return _csv("plate_stock.csv")


def machines() -> tuple[dict, ...]:
    return _csv("machines.csv")


def suppliers() -> tuple[dict, ...]:
    return _csv("suppliers.csv")


@lru_cache(maxsize=None)
def past_designs() -> tuple[dict, ...]:
    out = []
    for path in sorted((_pack() / "past_designs").glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["_file"] = f"past_designs/{path.name}"
        pdf = path.with_suffix(".pdf")
        if pdf.exists():
            doc["_pdf"] = f"past_designs/{pdf.name}"
        out.append(doc)
    return tuple(out)


def uri(file: str, anchor: str = "") -> str:
    return f"company_pack://{file}" + (f"#{anchor}" if anchor else "")


def normalize_grade(grade: str) -> str:
    return re.sub(r"[\s_-]", "", str(grade or "")).upper()


def get_material(grade: str) -> dict | None:
    key = normalize_grade(grade)
    for row in materials():
        aliases = [row["grade"], *str(row.get("aliases") or "").split("|")]
        if key in {normalize_grade(a) for a in aliases if a}:
            return row
    return None


YIELD_TEMPS = (20, 100, 150, 200, 250, 300, 350, 400)


def yield_at(material: dict, temp_c: float) -> tuple[float | None, str]:
    """Linear interpolation of the 0.2 % proof strength table in materials.csv.

    Below 20 °C the 20 °C value is used. Above the last tabulated value -> None.
    """
    points = [(t, material.get(f"rp02_{t}c_mpa")) for t in YIELD_TEMPS]
    points = [(t, v) for t, v in points if isinstance(v, (int, float))]
    if not points:
        return None, "no yield data"
    if temp_c <= points[0][0]:
        return float(points[0][1]), f"Rp0.2 at {points[0][0]} °C (design T at or below)"
    for (t0, v0), (t1, v1) in zip(points, points[1:]):
        if t0 <= temp_c <= t1:
            v = v0 + (v1 - v0) * (temp_c - t0) / (t1 - t0)
            return round(v, 1), f"Rp0.2 interpolated {t0}-{t1} °C"
    return None, f"design temperature {temp_c} °C above tabulated range (max {points[-1][0]} °C)"


def medium_rule(medium: str) -> tuple[str | None, dict | None]:
    """Map a free-text medium onto a company medium class via keywords."""
    text = (medium or "").lower()
    best = None
    for key, rule in rules()["media"].items():
        for kw in [key.replace("_", " "), *rule.get("keywords", [])]:
            if kw and kw.lower() in text:
                if best is None or len(kw) > best[2]:
                    best = (key, rule, len(kw))
    return (best[0], best[1]) if best else (None, None)


def stock_for(grade: str, min_thickness_mm: float, blank_size_mm: float) -> list[dict]:
    key = normalize_grade(grade)
    rows = [
        r
        for r in plate_stock()
        if normalize_grade(r["grade"]) == key
        and r["thickness_mm"] >= min_thickness_mm
        and min(r["plate_width_mm"], r["plate_length_mm"]) >= blank_size_mm
        and (r.get("qty_plates") or 0) > 0
    ]
    return sorted(rows, key=lambda r: r["thickness_mm"])


def machine(process: str, diameter_mm: float = 0, thickness_mm: float = 0, stainless: bool = False) -> dict | None:
    """Cheapest machine for a process whose envelope fits the part."""
    candidates = []
    for m in machines():
        if m["process"] != process:
            continue
        if diameter_mm and m.get("max_diameter_mm") and diameter_mm > m["max_diameter_mm"]:
            continue
        limit = m.get("max_thickness_stainless_mm" if stainless else "max_thickness_mm")
        if thickness_mm and limit and thickness_mm > limit:
            continue
        if stainless and m.get("stainless_ok") is False:
            continue
        candidates.append(m)
    return min(candidates, key=lambda m: m["rate_eur_per_h"]) if candidates else None


# --------------------------------------------------------------------------- search

def _documents() -> list[dict]:
    docs: list[dict] = []
    for name, key in (
        ("materials.csv", "grade"),
        ("plate_stock.csv", "stock_id"),
        ("machines.csv", "machine_id"),
        ("suppliers.csv", "item_id"),
    ):
        for row in _csv(name):
            text = " ".join(f"{k} {v}" for k, v in row.items() if v is not None)
            docs.append({"source": uri(name, f"{key}={row.get(key)}"), "kind": name[:-4], "data": row, "text": text})
    for section, body in rules().items():
        if isinstance(body, dict):
            for sub, val in body.items():
                text = f"{section} {sub} " + yaml.safe_dump(val, sort_keys=False)
                docs.append({"source": uri("rules.yaml", f"{section}.{sub}"), "kind": "rule", "data": {sub: val}, "text": text})
        else:
            docs.append({"source": uri("rules.yaml", section), "kind": "rule", "data": {section: body}, "text": f"{section} {body}"})
    for d in past_designs():
        data = {k: v for k, v in d.items() if not k.startswith("_")}
        sp = data.get("spec") or {}
        tags = f"DN{sp.get('dn')} PN{sp.get('pn')} {sp.get('flange_type')} {sp.get('material')} {sp.get('medium')} {(sp.get('adapter_pattern') or {}).get('standard', '')} past design job"
        docs.append(
            {
                "source": uri(d["_file"]),
                "pdf": uri(d["_pdf"]) if "_pdf" in d else None,
                "kind": "past_design",
                "data": data,
                "text": tags + " " + tags + " " + " ".join(data.get("lessons_learned", [])) + " " + json.dumps(data, ensure_ascii=False),
            }
        )
    return docs


_TOKEN = re.compile(r"[a-z0-9.]+")


def _tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.lower().replace("dn ", "dn").replace("pn ", "pn"))


def search(query: str, kinds: list[str] | None = None, top_k: int = 8) -> list[dict]:
    """Simple BM25-style keyword search over the whole company pack."""
    docs = [d for d in _documents() if not kinds or d["kind"] in kinds]
    q = set(_tokens(query))
    if not q:
        return []
    tokenized = [_tokens(d["text"]) for d in docs]
    n = len(docs)
    avg = sum(len(t) for t in tokenized) / max(n, 1)
    df = {term: sum(1 for t in tokenized if term in t) for term in q}
    scored = []
    for doc, toks in zip(docs, tokenized):
        score = 0.0
        for term in q:
            tf = toks.count(term)
            if not tf:
                continue
            idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
            score += idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * len(toks) / avg))
        if score > 0:
            scored.append((score, doc))
    scored.sort(key=lambda s: s[0], reverse=True)
    return [
        {"score": round(s, 3), "source": d["source"], "kind": d["kind"], "data": d["data"], **({"pdf": d["pdf"]} if d.get("pdf") else {})}
        for s, d in scored[:top_k]
    ]
