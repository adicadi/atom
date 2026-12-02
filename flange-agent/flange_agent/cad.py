"""CAD hand-off: turn a validated (READY_FOR_CAD) spec into an explicit 2D drawing package.

Every coordinate is computed here, by the same geometry code the checks use (checks.geometry.hole_layout),
so a drafting agent only *draws* - it never derives a dimension. The same entity list renders the
reference DXF (ezdxf) and the PNG preview, so the package, the DXF and the preview cannot diverge.

Frame: millimetres, model space 1:1. Face view centred at (0, 0), looking at the sealing face.
Section A-A (cut through two opposite hole centres) is drawn to the right, x = thickness direction.
"""
from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path

from . import company, store
from .checks.geometry import hole_layout
from .facts import LICENSED_STANDARD_FLAG

LAYERS = [
    {"name": "OUTLINE", "color": "white", "aci": 7, "linetype": "CONTINUOUS", "lineweight_mm": 0.5},
    {"name": "CENTER", "color": "red", "aci": 1, "linetype": "CENTER", "lineweight_mm": 0.18},
    {"name": "HATCH", "color": "cyan", "aci": 4, "linetype": "CONTINUOUS", "lineweight_mm": 0.18},
    {"name": "DIMS", "color": "green", "aci": 3, "linetype": "CONTINUOUS", "lineweight_mm": 0.18},
    {"name": "TEXT", "color": "yellow", "aci": 2, "linetype": "CONTINUOUS", "lineweight_mm": 0.25},
    {"name": "TITLE", "color": "white", "aci": 7, "linetype": "CONTINUOUS", "lineweight_mm": 0.35},
]


def _r(v: float) -> float:
    return round(float(v), 3)


def _pt(x: float, y: float) -> list[float]:
    return [_r(x), _r(y)]


def _fmt(v: float) -> str:
    return f"{v:g}"


class _Entities:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def add(self, etype: str, layer: str, view: str, **data) -> str:
        eid = f"E{len(self.items) + 1:03d}"
        self.items.append({"id": eid, "type": etype, "layer": layer, "view": view, **data})
        return eid


def build_package(run: dict) -> dict:
    final = run.get("final") or {}
    if final.get("status") != store.STATUS_READY:
        raise ValueError(f"run {run['run_id']} is {final.get('status') or run['status']}; CAD hand-off needs a finalized READY_FOR_CAD run")
    s = final["spec"]
    if float(s.get("center_bore_diameter_mm") or 0) > 0:
        raise ValueError("centre bore present - not supported by the hand-off (such runs need human review)")
    rules = company.rules()
    drawing_rules = rules.get("drawing", {})
    D, t = float(s["outer_diameter_mm"]), float(s["thickness_mm"])
    K, n, L = float(s["bolt_circle_mm"]), int(s["bolt_hole_count"]), float(s["bolt_hole_diameter_mm"])
    face = s.get("sealing_face") or {}
    d1, f1 = float(face.get("raised_face_diameter_mm") or 0), float(face.get("raised_face_height_mm") or 0)
    tb = t - f1  # plate behind the raised face
    holes = hole_layout(s)
    ent = _Entities()

    # ---------------------------------------------------------------- face view (front)
    FV = "face_view"
    ent.add("circle", "OUTLINE", FV, center=_pt(0, 0), radius=_r(D / 2), role="outer diameter D")
    if f1 > 0:
        ent.add("circle", "OUTLINE", FV, center=_pt(0, 0), radius=_r(d1 / 2), role="raised face d1")
    ent.add("circle", "CENTER", FV, center=_pt(0, 0), radius=_r(K / 2), role="bolt circle K (PCD)")
    ap = s.get("adapter_pattern")
    if ap:
        ent.add("circle", "CENTER", FV, center=_pt(0, 0), radius=_r(float(ap["bolt_circle_mm"]) / 2), role="adapter bolt circle")
    ext = D / 2 + 12
    ent.add("line", "CENTER", FV, start=_pt(-ext, 0), end=_pt(ext, 0), role="horizontal centre line")
    ent.add("line", "CENTER", FV, start=_pt(0, -ext), end=_pt(0, ext), role="vertical centre line")
    hole_list = []
    for i, h in enumerate(holes):
        angle = math.degrees(math.atan2(h["y"], h["x"])) % 360
        eid = ent.add("circle", "OUTLINE", FV, center=_pt(h["x"], h["y"]), radius=_r(h["d"] / 2), role=f"{h['label']} bolt hole", angle_deg=_r(angle))
        hole_list.append({"entity": eid, "pattern": h["label"], "center": _pt(h["x"], h["y"]), "diameter": _r(h["d"]), "angle_deg": _r(angle)})
        c = h["d"] / 2 + 4
        ent.add("line", "CENTER", FV, start=_pt(h["x"] - c, h["y"]), end=_pt(h["x"] + c, h["y"]), role="hole centre mark")
        ent.add("line", "CENTER", FV, start=_pt(h["x"], h["y"] - c), end=_pt(h["x"], h["y"] + c), role="hole centre mark")

    # section cut line A-A through the first hole and its opposite (n is even for EN patterns)
    a0 = math.radians(180.0 / n)
    cut = D / 2 + 8
    ent.add("line", "CENTER", FV, start=_pt(-cut * math.cos(a0), -cut * math.sin(a0)), end=_pt(cut * math.cos(a0), cut * math.sin(a0)), role="section plane A-A")
    ent.add("text", "TEXT", FV, position=_pt((cut + 4) * math.cos(a0), (cut + 4) * math.sin(a0)), height=5, text="A")
    ent.add("text", "TEXT", FV, position=_pt(-(cut + 10) * math.cos(a0), -(cut + 10) * math.sin(a0)), height=5, text="A")

    # face view dimensions
    ent.add("dimension", "DIMS", FV, kind="diameter", center=_pt(0, 0), radius=_r(D / 2), angle_deg=135, text=f"Ø{_fmt(D)}")
    if f1 > 0:
        ent.add("dimension", "DIMS", FV, kind="diameter", center=_pt(0, 0), radius=_r(d1 / 2), angle_deg=200, text=f"Ø{_fmt(d1)}")
    ent.add("dimension", "DIMS", FV, kind="diameter", center=_pt(0, 0), radius=_r(K / 2), angle_deg=250, text=f"PCD Ø{_fmt(K)}")
    h0 = holes[0]
    ent.add(
        "leader", "DIMS", FV,
        points=[_pt(h0["x"] + h0["d"] / 2 * 0.7, h0["y"] + h0["d"] / 2 * 0.7), _pt(D / 2 * 0.95, D / 2 * 0.85), _pt(D / 2 * 0.95 + 25, D / 2 * 0.85)],
        text=f"{n}× Ø{_fmt(L)} EQ. SP. ON PCD Ø{_fmt(K)} (±{rules['tolerances']['bolt_circle_position_mm']} position), holes straddle centre lines ({_fmt(180 / n)}° from horizontal)",
    )
    if ap:
        ent.add("text", "DIMS", FV, position=_pt(-D / 2, -D / 2 - 22), height=3.5,
                text=f"ADAPTER: {int(ap['bolt_hole_count'])}× Ø{_fmt(float(ap['bolt_hole_diameter_mm']))} ON PCD Ø{_fmt(float(ap['bolt_circle_mm']))} ({ap.get('standard', '')}), offset {_fmt(float(ap.get('angular_offset_deg') or 0))}°")
    ent.add("text", "TEXT", FV, position=_pt(-25, -D / 2 - 14), height=5, text="FACE VIEW")

    # ---------------------------------------------------------------- section A-A
    SV = "section_A-A"
    X0 = D / 2 + 70.0
    yi, yo = (K - L) / 2, (K + L) / 2
    centre = [_pt(X0, -yi), _pt(X0 + tb, -yi)]
    if f1 > 0:
        centre += [_pt(X0 + tb, -d1 / 2), _pt(X0 + t, -d1 / 2), _pt(X0 + t, d1 / 2), _pt(X0 + tb, d1 / 2)]
    centre += [_pt(X0 + tb, yi), _pt(X0, yi)]
    regions = {
        "centre region (with raised face)": centre,
        "outer ring above hole": [_pt(X0, yo), _pt(X0 + tb, yo), _pt(X0 + tb, D / 2), _pt(X0, D / 2)],
        "outer ring below hole": [_pt(X0, -D / 2), _pt(X0 + tb, -D / 2), _pt(X0 + tb, -yo), _pt(X0, -yo)],
    }
    for role, pts in regions.items():
        pid = ent.add("polyline", "OUTLINE", SV, points=pts, closed=True, role=role)
        ent.add("hatch", "HATCH", SV, boundary=pid, pattern="ANSI31", scale=1.0, angle_deg=0, role=f"section hatch - {role}")
    for y in (K / 2, -K / 2):
        ent.add("line", "CENTER", SV, start=_pt(X0 - 6, y), end=_pt(X0 + tb + 6, y), role="hole axis")
    ent.add("line", "CENTER", SV, start=_pt(X0 - 8, 0), end=_pt(X0 + t + 8, 0), role="flange axis")
    top = D / 2 + 14
    ent.add("dimension", "DIMS", SV, kind="linear", p1=_pt(X0, D / 2), p2=_pt(X0 + t, d1 / 2 if f1 > 0 else D / 2), base=_pt(X0, top + 10), direction="horizontal",
            text=f"{_fmt(t)} {rules['tolerances']['thickness']}", role="overall thickness incl. raised face")
    if f1 > 0:
        ent.add("dimension", "DIMS", SV, kind="linear", p1=_pt(X0, D / 2), p2=_pt(X0 + tb, D / 2), base=_pt(X0, top), direction="horizontal", text=f"{_fmt(tb)}", role="plate behind raised face")
        ent.add("dimension", "DIMS", SV, kind="linear", p1=_pt(X0 + tb, -d1 / 2), p2=_pt(X0 + t, -d1 / 2), base=_pt(X0, -D / 2 - 12), direction="horizontal", text=f"{_fmt(f1)}", role="raised face height f1")
        ent.add("dimension", "DIMS", SV, kind="linear", p1=_pt(X0 + t, -d1 / 2), p2=_pt(X0 + t, d1 / 2), base=_pt(X0 + t + 18, 0), direction="vertical", text=f"Ø{_fmt(d1)}", role="raised face diameter")
    ent.add("dimension", "DIMS", SV, kind="linear", p1=_pt(X0, -D / 2), p2=_pt(X0, D / 2), base=_pt(X0 - 22, 0), direction="vertical", text=f"Ø{_fmt(D)}", role="outer diameter")
    ent.add("dimension", "DIMS", SV, kind="linear", p1=_pt(X0, yi), p2=_pt(X0, yo), base=_pt(X0 - 10, 0), direction="vertical", text=f"Ø{_fmt(L)}", role="bolt hole")
    ra = face.get("finish_ra_um")
    if f1 > 0 and ra:
        ent.add("text", "TEXT", SV, position=_pt(X0 + t + 4, d1 / 2 + 6), height=3.5, text=f"Ra {_fmt(float(ra))} (sealing face {face.get('form', 'B1')})")
    ent.add("text", "TEXT", SV, position=_pt(X0 - 10, -D / 2 - 26), height=5, text="SECTION A-A")

    # ---------------------------------------------------------------- notes + title block
    gasket = s.get("gasket") or {}
    notes = [
        f"MATERIAL: {s['material']} - certificate {s.get('certificate')}",
        f"STANDARD BASIS: {s.get('standard_basis')} DN{s['dn']} PN{s.get('pn')} - mating dimensions per table ({LICENSED_STANDARD_FLAG})",
        f"DESIGN: {_fmt(float(s['design_pressure_bar']))} bar(g) / {_fmt(float(s['design_temperature_c']))} °C, {s['medium']}; corrosion allowance {_fmt(float(s['corrosion_allowance_mm']))} mm",
        f"GENERAL TOLERANCES: {rules['tolerances']['general']}; thickness {rules['tolerances']['thickness']}; hole position ±{rules['tolerances']['bolt_circle_position_mm']} on PCD",
        f"SURFACE: sealing face Ra {_fmt(float(ra)) if ra else '-'} µm, elsewhere Ra {_fmt(float((s.get('finish') or {}).get('general_ra_um') or 12.5))} µm; coating {(s.get('finish') or {}).get('coating', 'none')}",
        f"EDGES: {drawing_rules.get('edge_break', 'break all sharp edges 0.5-1 x 45°')}",
        f"MARKING: {(s.get('finish') or {}).get('marking', '-')} on outer rim",
        f"BOLTING (not supplied): {n}× {s['bolt_size']} cl. {s['bolt_property_class']}; GASKET: {gasket.get('type')} {_fmt(float(gasket.get('inner_diameter_mm') or 0))}/{_fmt(float(gasket.get('outer_diameter_mm') or 0))}",
    ]
    note_x, note_y = -D / 2, -D / 2 - 45
    for i, line in enumerate(notes):
        ent.add("text", "TEXT", "notes", position=_pt(note_x, note_y - i * 7), height=3.5, text=f"{i + 1}. {line}")
    tb_x, tb_y, tb_w, tb_h = X0 - 30, note_y - len(notes) * 7 - 12, 260.0, 42.0
    ent.add("polyline", "TITLE", "title_block", points=[_pt(tb_x, tb_y), _pt(tb_x + tb_w, tb_y), _pt(tb_x + tb_w, tb_y - tb_h), _pt(tb_x, tb_y - tb_h)], closed=True, role="title block frame")
    title = {
        "company": rules["company"]["name"],
        "title": f"{s['flange_type'].upper()} FLANGE DN{s['dn']} PN{s.get('pn')}",
        "drawing_no": f"{run['run_id']}-D01",
        "material": s["material"],
        "quantity": s["quantity"],
        "scale": "1:1 (model space, mm)",
        "date": date.today().isoformat(),
        "status": "READY_FOR_CAD - generated from validated spec",
    }
    for i, (k, v) in enumerate(title.items()):
        ent.add("text", "TITLE", "title_block", position=_pt(tb_x + 4, tb_y - 6 - i * 4.6), height=3.0, text=f"{k.replace('_', ' ').upper()}: {v}")

    counts: dict[str, int] = {}
    for e in ent.items:
        counts[e["type"]] = counts.get(e["type"], 0) + 1
    p_mpa = float(s["design_pressure_bar"]) / 10
    plate = next((r for r in final["test_report"] if r["test"] == "plate_thickness"), {"key_values": {}})["key_values"]
    bolts = next((r for r in final["test_report"] if r["test"] == "bolt_load"), {"key_values": {}})["key_values"]
    return {
        "run_id": run["run_id"],
        "drawing_no": title["drawing_no"],
        "units": "mm",
        "frame": "Face view centred at (0,0) looking at the sealing face; section A-A to the right, x = thickness direction, cut through two opposite hole centres.",
        "layers": LAYERS,
        "entities": ent.items,
        "holes": hole_list,
        "title_block": title,
        "notes": notes,
        "verification": {
            "entity_counts": counts,
            "hole_count": len(holes),
            "key_values_mm": {"D": D, "thickness": t, "K": K, "hole_diameter": L, "raised_face_d1": d1, "raised_face_f1": f1, "plate_behind_face": tb},
            "first_hole_angle_deg": _r(180.0 / n),
        },
        "engineering_basis": {
            "note": "Inputs for a later simulation (not performed here). Loads per ASME VIII-1 App. 2 as computed by the flange-agent checks.",
            "design_pressure_mpa": p_mpa,
            "design_temperature_c": float(s["design_temperature_c"]),
            "pressure_acts_inside_diameter_G_mm": plate.get("G_mm"),
            "gasket_reaction_diameter_G_mm": plate.get("G_mm"),
            "moment_arm_hG_mm": plate.get("hG_mm"),
            "bolt_load_operating_N": plate.get("W_operating_N"),
            "bolt_load_seating_N": plate.get("W_seating_N"),
            "bolt_circle_mm": K,
            "corrosion_allowance_mm": float(s["corrosion_allowance_mm"]),
            "material": s["material"],
            "allowable_stress_at_T_mpa": plate.get("S_design_T_mpa"),
            "pressure_thrust_N": bolts.get("H_pressure_thrust_N"),
            "missing_for_simulation": ["elastic modulus E(T)", "Poisson's ratio", "thermal expansion coefficient", "gasket stiffness"],
        },
    }


# ------------------------------------------------------------------------- reference DXF + preview

def write_dxf(pkg: dict, path: Path) -> None:
    import ezdxf

    doc = ezdxf.new("R2018", setup=True)
    doc.units = ezdxf.units.MM
    for layer in pkg["layers"]:
        lt = layer["linetype"] if layer["linetype"] in doc.linetypes else "CONTINUOUS"
        doc.layers.add(layer["name"], color=layer["aci"], linetype=lt, lineweight=int(layer["lineweight_mm"] * 100))
    msp = doc.modelspace()
    by_id: dict[str, object] = {}
    dimstyle = "EZDXF"
    for e in pkg["entities"]:
        attribs = {"layer": e["layer"]}
        kind = e["type"]
        if kind == "circle":
            by_id[e["id"]] = msp.add_circle(e["center"], e["radius"], dxfattribs=attribs)
        elif kind == "line":
            msp.add_line(e["start"], e["end"], dxfattribs=attribs)
        elif kind == "polyline":
            by_id[e["id"]] = msp.add_lwpolyline(e["points"], close=e.get("closed", False), dxfattribs=attribs)
        elif kind == "hatch":
            boundary = next(x for x in pkg["entities"] if x["id"] == e["boundary"])
            hatch = msp.add_hatch(color=4, dxfattribs=attribs)
            hatch.set_pattern_fill(e.get("pattern", "ANSI31"), scale=e.get("scale", 1.0), angle=e.get("angle_deg", 0))
            hatch.paths.add_polyline_path(boundary["points"], is_closed=True)
        elif kind == "text":
            msp.add_text(e["text"], height=e["height"], dxfattribs=attribs).set_placement(e["position"])
        elif kind == "leader":
            msp.add_lwpolyline(e["points"], dxfattribs=attribs)
            msp.add_text(e["text"], height=3.5, dxfattribs=attribs).set_placement([e["points"][-1][0] + 2, e["points"][-1][1]])
        elif kind == "dimension" and e["kind"] == "diameter":
            dim = msp.add_diameter_dim(center=e["center"], radius=e["radius"], angle=e["angle_deg"], text=e["text"], dimstyle=dimstyle, dxfattribs=attribs)
            dim.render()
        elif kind == "dimension" and e["kind"] == "linear":
            angle = 0 if e["direction"] == "horizontal" else 90
            dim = msp.add_linear_dim(base=e["base"], p1=e["p1"], p2=e["p2"], angle=angle, text=e["text"], dimstyle=dimstyle, dxfattribs=attribs)
            dim.render()
    doc.saveas(path)


def write_preview(dxf_path: Path, png_path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import ezdxf
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing.config import BackgroundPolicy, Configuration
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend

    doc = ezdxf.readfile(dxf_path)
    fig = plt.figure(figsize=(16, 11))
    ax = fig.add_axes([0, 0, 1, 1])
    config = Configuration(background_policy=BackgroundPolicy.WHITE)
    Frontend(RenderContext(doc), MatplotlibBackend(ax), config=config).draw_layout(doc.modelspace(), finalize=True)
    fig.savefig(png_path, dpi=110)
    plt.close(fig)


def create_handoff(run_id: str) -> dict:
    run = store.load(run_id)
    pkg = build_package(run)
    folder = store.run_dir(run_id)
    pkg_path = folder / "cad_handoff.json"
    dxf_path = folder / f"{run_id}-reference.dxf"
    png_path = folder / f"{run_id}-reference.png"
    pkg_path.write_text(json.dumps(pkg, indent=2, ensure_ascii=False), encoding="utf-8")
    write_dxf(pkg, dxf_path)
    write_preview(dxf_path, png_path)
    return {
        "package": pkg,
        "cad_handoff_json": str(pkg_path),
        "reference_dxf": str(dxf_path),
        "reference_png": str(png_path),
        "drawing_target_dxf": str(folder / f"{run_id}-drawing.dxf"),
    }
