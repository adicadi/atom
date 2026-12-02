#!/usr/bin/env python3
"""Deterministic HDPE pipe engineering, tooling CAD parameters, and starting recipe calculator.

Implements ISO 4065 / ISO 4427 sizing math so the AI agent never hallucinates
engineering dimensions, tolerances, or material costs.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, dataclass
from typing import Literal

MaterialGrade = Literal["PE100", "PE100-RC", "PE100-Blend-15R"]

MATERIALS: dict[str, dict[str, float | str]] = {
    "PE100": {
        "mrs_mpa": 10.0,
        "design_factor": 1.25,
        "sigma_mpa": 8.0,
        "density_kg_m3": 958.0,
        "cost_usd_per_kg": 1.85,
        "shrinkage_pct": 2.5,
        "standard": "ISO 4427 / ISO 4065",
    },
    "PE100-RC": {
        "mrs_mpa": 10.0,
        "design_factor": 1.25,
        "sigma_mpa": 8.0,
        "density_kg_m3": 960.0,
        "cost_usd_per_kg": 2.02,
        "shrinkage_pct": 2.4,
        "standard": "ISO 4427 / PAS 1075 (crack resistant)",
    },
    "PE100-Blend-15R": {
        "mrs_mpa": 10.0,
        "design_factor": 1.25,
        "sigma_mpa": 8.0,
        "density_kg_m3": 956.0,
        "cost_usd_per_kg": 1.66,
        "shrinkage_pct": 2.6,
        "standard": "ISO 4427 (non-potable / industrial blend)",
    },
}

STANDARD_SDRS = [41, 33, 26, 21, 17, 13.6, 11, 9, 7.4, 6]


@dataclass(frozen=True)
class PipeOrder:
    outer_diameter_mm: float
    pressure_bar: float
    design_life_years: int = 50
    target_cost_reduction_pct: float = 10.0
    crack_resistant: bool = False
    allow_recycled_blend: bool = True


def select_material(order: PipeOrder) -> str:
    if order.crack_resistant:
        return "PE100-RC"
    if order.target_cost_reduction_pct >= 8.0 and order.allow_recycled_blend:
        return "PE100-Blend-15R"
    return "PE100"


def select_sdr(outer_diameter_mm: float, min_wall_mm: float) -> float:
    raw_sdr = outer_diameter_mm / min_wall_mm
    for sdr in sorted(STANDARD_SDRS, reverse=True):
        if sdr <= raw_sdr + 0.35:
            return float(sdr)
    return float(STANDARD_SDRS[-1])


def calculate_pipe_design(order: PipeOrder) -> dict:
    grade = select_material(order)
    mat = MATERIALS[grade]
    sigma_mpa = float(mat["sigma_mpa"])
    density = float(mat["density_kg_m3"])
    cost_per_kg = float(mat["cost_usd_per_kg"])
    shrinkage_pct = float(mat["shrinkage_pct"])

    # ISO 4065 / Barlow formula: e = (P_MPa * DN) / (2 * sigma + P_MPa)
    p_mpa = order.pressure_bar / 10.0
    min_wall_mm = (p_mpa * order.outer_diameter_mm) / (2.0 * sigma_mpa + p_mpa)
    sdr = select_sdr(order.outer_diameter_mm, min_wall_mm)
    nominal_wall_mm = round(max(min_wall_mm, order.outer_diameter_mm / sdr), 2)

    # ISO 4427 tolerances
    od_tol_plus_mm = round(max(0.3, 0.009 * order.outer_diameter_mm), 2)
    wall_tol_plus_mm = round(0.1 * nominal_wall_mm + 0.1, 2)
    max_ovality_mm = round(max(1.2, 0.02 * order.outer_diameter_mm), 2)

    # Target production wall sits tightly above minimum to save resin
    target_wall_mm = round(nominal_wall_mm + 0.25 * wall_tol_plus_mm, 2)
    baseline_wall_mm = round(nominal_wall_mm + 0.70 * wall_tol_plus_mm, 2)

    def mass_kg_per_m(wall_mm: float) -> float:
        r_out = (order.outer_diameter_mm / 2.0) / 1000.0
        r_in = ((order.outer_diameter_mm - 2.0 * wall_mm) / 2.0) / 1000.0
        area_m2 = math.pi * (r_out**2 - r_in**2)
        return area_m2 * density

    target_kg_m = round(mass_kg_per_m(target_wall_mm), 3)
    baseline_kg_m = round(mass_kg_per_m(baseline_wall_mm), 3)
    baseline_pe100_cost_m = round(baseline_kg_m * float(MATERIALS["PE100"]["cost_usd_per_kg"]), 3)
    target_cost_m = round(target_kg_m * cost_per_kg, 3)
    cost_reduction_pct = round((1.0 - target_cost_m / baseline_pe100_cost_m) * 100.0, 2)

    # Parametric CAD tooling dimensions (Step 2)
    draw_down_ratio = 1.15
    die_gap_mm = round(nominal_wall_mm * draw_down_ratio, 2)
    die_od_mm = round(order.outer_diameter_mm * 1.12, 2)
    mandrel_od_mm = round(die_od_mm - 2.0 * die_gap_mm, 2)
    sizing_sleeve_id_mm = round(order.outer_diameter_mm * (1.0 + shrinkage_pct / 100.0), 2)

    # Starting extrusion recipe (Step 3)
    haul_off_m_per_min = round(max(0.5, min(2.2, 130.0 / order.outer_diameter_mm)), 2)
    throughput_kg_per_hr = round(target_kg_m * haul_off_m_per_min * 60.0, 1)
    screw_rpm = round(throughput_kg_per_hr / 4.2, 1)

    return {
        "order": asdict(order),
        "design": {
            "material_grade": grade,
            "standard": mat["standard"],
            "design_stress_mpa": sigma_mpa,
            "calculated_min_wall_mm": round(min_wall_mm, 2),
            "sdr": sdr,
            "nominal_wall_mm": nominal_wall_mm,
            "target_wall_mm": target_wall_mm,
            "tolerances": {
                "od_mm": f"+{od_tol_plus_mm} / -0.0",
                "wall_mm": f"+{wall_tol_plus_mm} / -0.0",
                "max_ovality_mm": max_ovality_mm,
            },
            "economics": {
                "target_mass_kg_per_m": target_kg_m,
                "baseline_mass_kg_per_m": baseline_kg_m,
                "target_cost_usd_per_m": target_cost_m,
                "baseline_pe100_cost_usd_per_m": baseline_pe100_cost_m,
                "estimated_cost_reduction_pct": cost_reduction_pct,
            },
        },
        "cad_tooling": {
            "die_outer_diameter_mm": die_od_mm,
            "mandrel_diameter_mm": mandrel_od_mm,
            "die_mandrel_gap_mm": die_gap_mm,
            "draw_down_ratio": draw_down_ratio,
            "vacuum_sizing_sleeve_id_mm": sizing_sleeve_id_mm,
            "shrinkage_compensation_pct": shrinkage_pct,
            "gate_1_requires_approval": True,
        },
        "starting_recipe": {
            "melt_temp_c": 205.0,
            "screw_rpm": screw_rpm,
            "haul_off_speed_m_per_min": haul_off_m_per_min,
            "vacuum_bar": -0.35,
            "cooling_water_temp_c": 18.0,
            "expected_throughput_kg_per_hr": throughput_kg_per_hr,
            "gate_2_requires_qa_signoff": True,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="AtomLine HDPE pipe engineering calculator")
    parser.add_argument("--od", type=float, default=110.0, help="Outer diameter in mm (default: 110)")
    parser.add_argument("--pressure", type=float, default=16.0, help="Pressure rating in bar (default: 16)")
    parser.add_argument("--life", type=int, default=50, help="Design life in years (default: 50)")
    parser.add_argument("--cost-reduction", type=float, default=10.0, help="Target cost reduction %% (default: 10)")
    parser.add_argument("--crack-resistant", action="store_true", help="Require PE100-RC grade")
    parser.add_argument("--no-recycled", action="store_true", help="Disallow recycled blend")
    args = parser.parse_args()

    order = PipeOrder(
        outer_diameter_mm=args.od,
        pressure_bar=args.pressure,
        design_life_years=args.life,
        target_cost_reduction_pct=args.cost_reduction,
        crack_resistant=args.crack_resistant,
        allow_recycled_blend=not args.no_recycled,
    )
    print(json.dumps(calculate_pipe_design(order), indent=2))


if __name__ == "__main__":
    main()
