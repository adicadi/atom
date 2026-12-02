#!/usr/bin/env python3
"""Industrial 3D dataset catalog & point-cloud anomaly inspector for AtomLine.

Grounded in https://github.com/jonathanwvd/awesome-industrial-datasets:
- 3D-ADAM (real industrial image + 3D point-cloud surface defect localization)
- IEC3D-AD (industrial equipment component 3D point-cloud anomaly detection)
- MVTec ITODD (3D industrial object detection & pose estimation)
- AutoVI (production-line visual inspection including pipes & fasteners)
- ORNL BAAM Thermal (large-scale polymer extrusion thermal imaging)

Supports loading real ASCII .ply/.xyz point clouds from `atomline/datasets/`
when present, and generates live 3D-ADAM/IEC3D-AD-compatible laser ring scan
point clouds from the active HDPE pipe telemetry.
"""

from __future__ import annotations

import math
import random
from pathlib import Path
from typing import Any

DATASETS_DIR = Path(__file__).resolve().parent / "datasets"

INDUSTRIAL_3D_CATALOG: list[dict[str, Any]] = [
    {
        "id": "3d-adam",
        "name": "3D-ADAM",
        "source": "https://github.com/jonathanwvd/awesome-industrial-datasets",
        "modality": ["Image", "3D Point Cloud"],
        "task": "3D Surface Anomaly Detection & Defect Segmentation",
        "atomline_role": "Primary schema for 3D laser-ring pipe surface bubble, dent, and die-line localization.",
    },
    {
        "id": "iec3d-ad",
        "name": "IEC3D-AD",
        "source": "https://github.com/jonathanwvd/awesome-industrial-datasets",
        "modality": ["Image", "3D Point Cloud"],
        "task": "Industrial Equipment Component 3D Anomaly Detection",
        "atomline_role": "Geometry-first 3D ovality & dimensional deviation scoring around the extrusion ring.",
    },
    {
        "id": "mvtec-itodd",
        "name": "MVTec ITODD",
        "source": "https://github.com/jonathanwvd/awesome-industrial-datasets",
        "modality": ["3D Point Cloud", "Depth", "Grayscale"],
        "task": "Industrial 3D Object Detection & Pose Estimation",
        "atomline_role": "Pose estimation benchmark for the 6-DOF IPR sorting robot picking pipe segments.",
    },
    {
        "id": "autovi",
        "name": "AutoVI (Renault)",
        "source": "https://github.com/jonathanwvd/awesome-industrial-datasets",
        "modality": ["RGB Images"],
        "task": "Assembly-Line Pipe & Fastener Visual Inspection",
        "atomline_role": "Real plant-lighting reference for pipe surface defect classification.",
    },
    {
        "id": "ornl-baam-thermal",
        "name": "ORNL BAAM Thermal",
        "source": "https://github.com/jonathanwvd/awesome-industrial-datasets",
        "modality": ["Thermal Images"],
        "task": "Polymer Extrusion Thermal Anomaly Detection",
        "atomline_role": "Melt-zone thermal profile reference for extruder barrel and cooling bath.",
    },
]


def load_local_ply_points(limit: int = 800) -> list[dict[str, float]] | None:
    """Load the first ASCII .ply or .xyz file dropped into atomline/datasets/, if any."""
    if not DATASETS_DIR.is_dir():
        return None
    for path in sorted(DATASETS_DIR.iterdir()):
        if path.suffix.lower() not in (".ply", ".xyz"):
            continue
        points: list[dict[str, float]] = []
        in_header = path.suffix.lower() == ".ply"
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if in_header:
                if stripped == "end_header":
                    in_header = False
                continue
            parts = stripped.split()
            if len(parts) >= 3:
                try:
                    points.append({
                        "x": round(float(parts[0]), 4),
                        "y": round(float(parts[1]), 4),
                        "z": round(float(parts[2]), 4),
                        "dev_mm": 0.0,
                    })
                except ValueError:
                    continue
            if len(points) >= limit:
                break
        if points:
            return points
    return None


def generate_pipe_point_cloud(
    outer_diameter_mm: float,
    measured_wall_mm: float,
    target_wall_mm: float,
    ovality_mm: float,
    defect_type: str | None = None,
    rings: int = 14,
    points_per_ring: int = 36,
) -> dict[str, Any]:
    """Generate a 3D laser-scanner point cloud (IEC3D-AD / 3D-ADAM XYZ + deviation schema)."""
    local_points = load_local_ply_points()
    if local_points is not None:
        return {
            "source_dataset": "local-ply-file",
            "schema": "IEC3D-AD / 3D-ADAM XYZ",
            "point_count": len(local_points),
            "anomaly_score": 0.0,
            "max_deviation_mm": 0.0,
            "points": local_points,
        }

    radius_m = (outer_diameter_mm / 2.0) / 1000.0
    ovality_m = (ovality_mm / 2.0) / 1000.0
    wall_delta_mm = measured_wall_mm - target_wall_mm

    points: list[dict[str, float]] = []
    max_dev = 0.0
    anomaly_points = 0

    for r_idx in range(rings):
        # Scan window spanning +/- 0.45 m around the ultrasonic gauge ring (x = 0.0)
        x_pos = -0.45 + (0.90 * r_idx / max(1, rings - 1))
        for p_idx in range(points_per_ring):
            theta = (2.0 * math.pi * p_idx) / points_per_ring
            # Base cylindrical surface with ovality
            r_local = radius_m + ovality_m * math.cos(2.0 * theta) + random.uniform(-0.0004, 0.0004)
            dev_mm = abs(wall_delta_mm) * 0.45 + abs(ovality_mm * 0.2 * math.cos(2.0 * theta))

            # Localized 3D surface bubble / protrusion (3D-ADAM style geometric anomaly)
            if defect_type is not None:
                dist = math.hypot(x_pos - 0.05, theta - 1.1)
                if dist < 0.45:
                    bump_mm = 3.2 * math.exp(-(dist * dist) / 0.06)
                    r_local += bump_mm / 1000.0
                    dev_mm += bump_mm

            if dev_mm > 0.65:
                anomaly_points += 1
            if dev_mm > max_dev:
                max_dev = dev_mm

            # Scale visually to match the 3D scene pipe radius (~0.18 * od/110)
            vis_r = r_local * (0.18 / 0.055)
            y_pos = 1.35 + vis_r * math.sin(theta)
            z_pos = vis_r * math.cos(theta)
            points.append({
                "x": round(x_pos, 4),
                "y": round(y_pos, 4),
                "z": round(z_pos, 4),
                "dev_mm": round(dev_mm, 3),
            })

    anomaly_score = round(min(1.0, (anomaly_points / max(1, len(points))) * 4.5 + (0.35 if defect_type else 0.0)), 3)
    return {
        "source_dataset": "3D-ADAM / IEC3D-AD synthetic twin",
        "catalog_url": "https://github.com/jonathanwvd/awesome-industrial-datasets",
        "schema": "XYZ + surface deviation (mm)",
        "point_count": len(points),
        "anomaly_points": anomaly_points,
        "anomaly_score": anomaly_score,
        "max_deviation_mm": round(max_dev, 3),
        "defect_type": defect_type,
        "points": points,
    }
