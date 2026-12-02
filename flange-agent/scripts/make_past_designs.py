"""Generate company_pack/past_designs/*.json + *.pdf (FICTIONAL earlier jobs).

Numbers are computed with the same deterministic checks, so the archive is internally consistent.
Run: python scripts/make_past_designs.py
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from flange_agent import checks, standards  # noqa: E402
from flange_agent.spec import SPEC_TEMPLATE  # noqa: E402

OUT = ROOT / "company_pack" / "past_designs"

JOBS = [
    dict(job="PD-2024-011", date="2024-03-14", customer="Stadtwerke Beispielstadt (fictional)", flange_type="blind", dn=100, pn=16, p=16, t=60, medium="cooling water", material="P265GH", qty=24, thickness=22, gasket="fiber_sheet_2mm", ca=1.0,
         lessons=["Table C = 20 mm failed the UG-34 gasket-seating case with fibre gasket; 22 mm overall from 25 mm plate passed.", "Customer accepted +2 mm deviation from EN 1092-1 C (mating dimensions unchanged)."]),
    dict(job="PD-2024-027", date="2024-07-02", customer="Papierfabrik Nord (fictional)", flange_type="blind", dn=150, pn=40, p=40, t=250, medium="saturated steam", material="P265GH", qty=8, thickness=36, gasket="spiral_wound_ss_graphite", ca=1.0,
         lessons=["Fibre gasket close to its 250 C limit - spiral wound SS/graphite chosen; seating load drives thickness.", "Sealing face Ra 3.2-6.3 required for spiral wound."]),
    dict(job="PD-2025-003", date="2025-01-20", customer="Druckluft Service GmbH (fictional)", flange_type="blind", dn=200, pn=10, p=10, t=40, medium="compressed air", material="P265GH", qty=4, thickness=28, gasket="fiber_sheet_3mm", ca=0.5,
         lessons=["S235JR requested; 3.1 stock only up to 30 mm, finished 28 mm would need 31 mm plate - switched to P265GH."]),
    dict(job="PD-2025-014", date="2025-04-08", customer="Molkerei Alpenblick (fictional)", flange_type="blind", dn=50, pn=16, p=10, t=80, medium="caustic cleaning solution (NaOH)", material="1.4404", qty=40, thickness=24, gasket="epdm_sheet_3mm", ca=0.0,
         lessons=["CIP caustic is fluid group 1 by company rule; only 1.4404/1.4571 and PTFE/EPDM gaskets allowed."]),
    dict(job="PD-2025-031", date="2025-09-11", customer="Pumpen Handel Süd (fictional)", flange_type="adapter", dn=100, pn=16, p=10, t=40, medium="water", material="P265GH", qty=6, thickness=24, gasket="fiber_sheet_2mm", ca=1.0, od=235,
         adapter="ASME B16.5 Class 150 NPS 4", offset=22.5,
         lessons=["EN K180 8xD18 + ASME BC190.5 8xD19.1: offset ASME pattern by 22.5 deg to keep ligament; OD raised to 235 mm for edge distance."]),
    dict(job="PD-2026-005", date="2026-02-17", customer="Offshore Kühlung AS (fictional)", flange_type="blind", dn=150, pn=16, p=10, t=35, medium="seawater", material="1.4462", qty=3, thickness=24, gasket="epdm_sheet_3mm", ca=0.0,
         lessons=["1.4404 limited to 25 C in seawater by company rule - duplex 1.4462 used.", "Duplex plate lead time 4 weeks if not in stock."]),
]


def build(job: dict) -> dict:
    row = standards.en1092_row(job["dn"], job["pn"])
    gasket = standards.en1514_ibc(job["dn"], job["pn"])
    s = copy.deepcopy(SPEC_TEMPLATE)
    s.update(
        flange_type=job["flange_type"], dn=job["dn"], pn=job["pn"], design_pressure_bar=job["p"], design_temperature_c=job["t"], medium=job["medium"],
        material=job["material"], outer_diameter_mm=job.get("od", row["D"]), thickness_mm=job["thickness"], bolt_circle_mm=row["K"],
        bolt_hole_count=row["n"], bolt_hole_diameter_mm=row["L"], bolt_size=row["bolt"], corrosion_allowance_mm=job["ca"], quantity=job["qty"],
    )
    s["sealing_face"].update(raised_face_diameter_mm=row["d1"], raised_face_height_mm=row["f1"], finish_ra_um=3.2 if "spiral" in job["gasket"] else 6.3)
    s["gasket"].update(type=job["gasket"], inner_diameter_mm=gasket["d1"], outer_diameter_mm=gasket["d2"])
    if job.get("adapter"):
        a = standards.asme_row_from_text(job["adapter"])
        s["adapter_pattern"] = {"standard": job["adapter"], "bolt_circle_mm": a["BC"], "bolt_hole_count": a["n"], "bolt_hole_diameter_mm": a["hole"], "bolt_size": a["bolt"], "bolt_property_class": "B7", "angular_offset_deg": job["offset"]}
    res = checks.run_all(s)
    cost = next(r for r in res["results"] if r["test"] == "cost")["details"]
    plate = next(r for r in res["results"] if r["test"] == "plate_thickness")["details"]
    return {
        "job_id": job["job"],
        "date": job["date"],
        "customer": job["customer"],
        "fictional": True,
        "status": "delivered" if res["all_passed"] else "delivered with concession",
        "spec": res["spec"],
        "check_summary": res["summary"],
        "plate_t_required_mm": round(plate.get("t_required_mm", 0), 2),
        "unit_cost_eur": round(cost["unit_cost_eur"], 2),
        "unit_price_quoted_eur": round(cost["unit_price_quote_eur"], 2),
        "lessons_learned": job["lessons"],
    }


def pdf(doc: dict, path: Path) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    s = doc["spec"]
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    y = h - 20 * mm
    c.setFont("Helvetica-Bold", 14)
    c.drawString(20 * mm, y, f"Nordwerk Flanschtechnik GmbH (FICTIONAL) - Job {doc['job_id']}")
    y -= 8 * mm
    c.setFont("Helvetica", 9)
    c.drawString(20 * mm, y, f"{doc['date']} | {doc['customer']} | status: {doc['status']} | sample data for demonstration only")
    y -= 10 * mm
    lines = [
        f"{s['flange_type']} flange DN{s['dn']} PN{s['pn']} - {s['material']} - qty {s['quantity']}",
        f"Design: {s['design_pressure_bar']} bar / {s['design_temperature_c']} C, medium {s['medium']}, CA {s['corrosion_allowance_mm']} mm",
        f"D {s['outer_diameter_mm']} | t {s['thickness_mm']} (overall) | K {s['bolt_circle_mm']} | {s['bolt_hole_count']} x D{s['bolt_hole_diameter_mm']} | {s['bolt_size']} {s['bolt_property_class']}",
        f"Face {s['sealing_face']['form']} d1 {s['sealing_face']['raised_face_diameter_mm']} f1 {s['sealing_face']['raised_face_height_mm']} Ra {s['sealing_face']['finish_ra_um']}",
        f"Gasket {s['gasket']['type']} {s['gasket']['inner_diameter_mm']}/{s['gasket']['outer_diameter_mm']}",
        f"Adapter: {s['adapter_pattern']}" if s.get("adapter_pattern") else "Adapter: none",
        f"Tolerances {s['tolerances']['general']} | certificate {s['certificate']}",
        f"UG-34 t_req {doc['plate_t_required_mm']} mm | checks: {doc['check_summary']}",
        f"Unit cost {doc['unit_cost_eur']} EUR | quoted {doc['unit_price_quoted_eur']} EUR",
        "Lessons learned:",
        *[f"  - {l}" for l in doc["lessons_learned"]],
    ]
    for line in lines:
        for chunk in [line[i : i + 110] for i in range(0, len(line), 110)]:
            c.drawString(20 * mm, y, chunk)
            y -= 5.5 * mm
    # simple face view
    cx, cy, scale = w / 2, 70 * mm, 50 * mm / (s["outer_diameter_mm"] / 2)
    c.circle(cx, cy, s["outer_diameter_mm"] / 2 * scale)
    c.circle(cx, cy, s["sealing_face"]["raised_face_diameter_mm"] / 2 * scale)
    from flange_agent.checks.geometry import hole_layout

    for hole in hole_layout(s):
        c.circle(cx + hole["x"] * scale, cy + hole["y"] * scale, hole["d"] / 2 * scale)
    c.setFont("Helvetica", 8)
    c.drawString(20 * mm, 15 * mm, "Face view, not to scale for manufacture. FICTIONAL sample document.")
    c.save()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for job in JOBS:
        doc = build(job)
        (OUT / f"{job['job']}.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
        pdf(doc, OUT / f"{job['job']}.pdf")
        print(job["job"], doc["status"], doc["check_summary"], doc["unit_cost_eur"])


if __name__ == "__main__":
    main()
