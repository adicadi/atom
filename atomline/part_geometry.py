"""Read a flat plate part from a CadCraft DXF for the AtomLine 3D "Part" view.

Stdlib only. Reads the ENTITIES section and returns a JSON-serializable dict:
an outer outline (arcs sampled to line segments), cut-out outlines, and round
holes. Closed LWPOLYLINEs on the Outline layer are classified by area: the
largest is the outer outline and the rest are cut-outs. CIRCLEs on the Holes
or Outline layers are holes. Other layers are ignored.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

OUTLINE_LAYER = "outline"
HOLE_LAYERS = {"holes", "outline"}
ARC_STEP_DEG = 6.0


def _read_pairs(text: str) -> list[tuple[str, str]]:
    lines = text.splitlines()
    return [(lines[i].strip(), lines[i + 1].strip()) for i in range(0, len(lines) - 1, 2)]


def _entities(pairs: list[tuple[str, str]]) -> list[dict[str, Any]]:
    start = next((i for i, p in enumerate(pairs) if p == ("2", "ENTITIES")), None)
    if start is None:
        raise ValueError("DXF has no ENTITIES section")
    entities: list[dict[str, Any]] = []
    for code, value in pairs[start + 1:]:
        if code == "0":
            if value == "ENDSEC":
                break
            entities.append({"type": value, "codes": []})
        elif entities:
            entities[-1]["codes"].append((code, value))
    return entities


def _layer(entity: dict[str, Any]) -> str:
    return next((v for c, v in entity["codes"] if c == "8"), "0").lower()


def _lwpolyline_vertices(entity: dict[str, Any]) -> tuple[list[tuple[float, float, float]], bool]:
    """Return (x, y, bulge) vertices and the closed flag of an LWPOLYLINE."""
    closed = False
    vertices: list[list[float]] = []
    for code, value in entity["codes"]:
        if code == "70":
            closed = bool(int(value) & 1)
        elif code == "10":
            vertices.append([float(value), 0.0, 0.0])
        elif code == "20" and vertices:
            vertices[-1][1] = float(value)
        elif code == "42" and vertices:
            vertices[-1][2] = float(value)
    return [(x, y, b) for x, y, b in vertices], closed


def _sample_arc(p0: tuple[float, float], p1: tuple[float, float], bulge: float) -> list[tuple[float, float]]:
    """Interior points of the arc from p0 to p1 described by a DXF bulge."""
    chord = math.dist(p0, p1)
    if chord == 0.0:
        return []
    sweep = 4.0 * math.atan(bulge)
    radius = chord / 2.0 * (1.0 + bulge * bulge) / (2.0 * abs(bulge))
    # The centre lies on the left of p0 -> p1 for a counter-clockwise arc under a semicircle.
    h = chord / 2.0 * (1.0 - bulge * bulge) / (2.0 * bulge)
    cx = (p0[0] + p1[0]) / 2.0 - (p1[1] - p0[1]) / chord * h
    cy = (p0[1] + p1[1]) / 2.0 + (p1[0] - p0[0]) / chord * h
    a0 = math.atan2(p0[1] - cy, p0[0] - cx)
    steps = max(2, int(math.ceil(math.degrees(abs(sweep)) / ARC_STEP_DEG)))
    return [
        (cx + radius * math.cos(a0 + sweep * i / steps), cy + radius * math.sin(a0 + sweep * i / steps))
        for i in range(1, steps)
    ]


def _outline_points(vertices: list[tuple[float, float, float]], closed: bool) -> list[list[float]]:
    points: list[list[float]] = []
    count = len(vertices)
    for i, (x, y, bulge) in enumerate(vertices):
        points.append([x, y])
        if bulge != 0.0 and (closed or i < count - 1):
            nxt = vertices[(i + 1) % count]
            points.extend([list(p) for p in _sample_arc((x, y), (nxt[0], nxt[1]), bulge)])
    return points


def _area(points: list[list[float]]) -> float:
    total = 0.0
    for i, (x0, y0) in enumerate(points):
        x1, y1 = points[(i + 1) % len(points)]
        total += x0 * y1 - x1 * y0
    return abs(total) / 2.0


def part_from_dxf(path: str | Path, thickness_mm: float, name: str | None = None) -> dict[str, Any]:
    """Build the part geometry for a flat plate from a CadCraft DXF file.

    Args:
        path: DXF file to read.
        thickness_mm: Plate thickness; the DXF is 2D and carries none.
        name: Display name; defaults to the file stem.

    Returns:
        Dict with ``outline``, ``cutouts``, ``holes``, ``bbox_mm``,
        ``thickness_mm`` and ``volume_mm3``.

    Raises:
        ValueError: The file has no closed polyline on the Outline layer.
    """
    dxf = Path(path)
    entities = _entities(_read_pairs(dxf.read_text(errors="replace")))
    loops: list[list[list[float]]] = []
    holes: list[dict[str, float]] = []
    for entity in entities:
        layer = _layer(entity)
        if entity["type"] == "LWPOLYLINE" and layer == OUTLINE_LAYER:
            vertices, closed = _lwpolyline_vertices(entity)
            if closed and len(vertices) >= 3:
                loops.append(_outline_points(vertices, closed))
        elif entity["type"] == "CIRCLE" and layer in HOLE_LAYERS:
            values = dict(entity["codes"])
            holes.append({"cx": float(values["10"]), "cy": float(values["20"]), "r": float(values["40"])})
    if not loops:
        raise ValueError(f"{dxf.name}: no closed polyline on the Outline layer")
    loops.sort(key=_area, reverse=True)
    outline, cutouts = loops[0], loops[1:]
    xs, ys = [p[0] for p in outline], [p[1] for p in outline]
    area = _area(outline) - sum(_area(c) for c in cutouts) - sum(math.pi * h["r"] ** 2 for h in holes)
    return {
        "name": name or dxf.stem,
        "source_dxf": dxf.name,
        "thickness_mm": float(thickness_mm),
        "outline": outline,
        "cutouts": cutouts,
        "holes": holes,
        "bbox_mm": [min(xs), min(ys), max(xs), max(ys)],
        "volume_mm3": round(area * float(thickness_mm), 1),
    }
