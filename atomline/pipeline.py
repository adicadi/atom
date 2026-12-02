#!/usr/bin/env python3
"""AtomLine 7-stage Material Passport, Process Planner, Trial Runner (v0 -> v1), and Learning loop.

Stage 1 (research) runs live Tavily web research paired with deterministic ISO 4065/4427
pipe sizing. Stage 2 (cad) uses a clean placeholder structure until SolidCraft/CadCraft
dimensions are attached via /passport/cad.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import time
from pathlib import Path
from typing import Any

from part_geometry import part_from_dxf
from pipe_engineering import PipeOrder, calculate_pipe_design
from research import run_pipe_research

ATOMLINE_DIR = Path(__file__).resolve().parent
PASSPORT_PATH = ATOMLINE_DIR / "passport.json"
KNOWLEDGE_BASE_PATH = ATOMLINE_DIR / "knowledge_base.json"


def default_passport() -> dict[str, Any]:
    """Create a fresh 7-stage Material Passport with placeholders for Research & CAD."""
    return {
        "passport_id": f"MP-{time.strftime('%Y%m%d')}-110-PN16",
        "order": {
            "order_id": "ORD-110-PN16",
            "outer_diameter_mm": 110.0,
            "pressure_bar": 16.0,
            "design_life_years": 50,
            "target_cost_reduction_pct": 10.0,
            "saw_length_m": 6.0,
        },
        "stages": {
            "research": {
                "status": "pending",
                "owner": "tavily-research",
                "placeholder": False,
                "data": {
                    "material_grade": "PE100-Blend-15R",
                    "standard": "ISO 4427 / ISO 4065",
                    "sdr": 11.0,
                    "min_wall_mm": 10.0,
                    "shrinkage_pct": 2.6,
                    "required_tests": [
                        "Hydrostatic pressure test (ISO 1167, 20C / 100h)",
                        "Melt flow rate (MFR, ISO 1133)",
                        "Density & carbon black dispersion (ISO 18553)",
                    ],
                    "citations": [],
                    "sources": [],
                },
            },
            "cad": {
                "status": "placeholder",
                "owner": "teammate-cadcraft",
                "placeholder": True,
                "data": {
                    "dxf_path": "[placeholder: tooling_110mm_sdr11.dxf]",
                    "pipe_od_mm": 110.0,
                    "nominal_wall_mm": 10.0,
                    "die_outer_diameter_mm": 123.2,
                    "mandrel_diameter_mm": 100.2,
                    "die_mandrel_gap_mm": 11.5,
                    "vacuum_sizing_sleeve_id_mm": 112.86,
                    "bom": [
                        "Die head bushing 123.2 mm",
                        "Mandrel pin 100.2 mm",
                        "Vacuum calibration sleeve 112.86 mm",
                    ],
                },
            },
            "design_check": {
                "status": "done",
                "gate": "Gate 1 (Design Engineer)",
                "approved_by": None,
                "retries": 0,
                "data": {
                    "passed": True,
                    "checks": [
                        {"item": "ISO 4065 min wall & SDR 11", "passed": True, "detail": "10.00 mm verified"},
                        {"item": "Die/mandrel draw-down gap", "passed": True, "detail": "11.50 mm (1.15x)"},
                        {"item": "Vacuum sleeve thermal shrinkage", "passed": True, "detail": "112.86 mm (+2.6%)"},
                    ],
                },
            },
            "process_planner": {
                "status": "pending",
                "data": None,
            },
            "trial": {
                "status": "pending",
                "gate": "Gate 2 (QA Head)",
                "approved_by": None,
                "rounds": [],
                "data": None,
            },
            "production": {
                "status": "pending",
                "golden_recipe_locked": False,
                "data": None,
            },
            "learning": {
                "status": "pending",
                "data": None,
            },
        },
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def load_knowledge_base() -> list[dict[str, Any]]:
    if KNOWLEDGE_BASE_PATH.is_file():
        try:
            data = json.loads(KNOWLEDGE_BASE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return []


def save_knowledge_base(entries: list[dict[str, Any]]) -> None:
    KNOWLEDGE_BASE_PATH.write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")


def load_passport() -> dict[str, Any]:
    if PASSPORT_PATH.is_file():
        try:
            return json.loads(PASSPORT_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    passport = default_passport()
    save_passport(passport)
    return passport


def save_passport(passport: dict[str, Any]) -> None:
    passport["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    PASSPORT_PATH.write_text(json.dumps(passport, indent=2) + "\n", encoding="utf-8")


def run_research_stage(
    passport: dict[str, Any],
    *,
    query: str | None = None,
    depth: str = "advanced",
    max_results: int = 5,
    save: bool = True,
) -> dict[str, Any]:
    """Run live Tavily web research for Stage 1 and combine with deterministic ISO 4065 math."""
    order_cfg = passport["order"]
    od_mm = float(order_cfg.get("outer_diameter_mm", 110.0))
    pressure_bar = float(order_cfg.get("pressure_bar", 16.0))
    life_years = int(order_cfg.get("design_life_years", 50))
    cost_red = float(order_cfg.get("target_cost_reduction_pct", 10.0))

    calc = calculate_pipe_design(
        PipeOrder(
            outer_diameter_mm=od_mm,
            pressure_bar=pressure_bar,
            design_life_years=life_years,
            target_cost_reduction_pct=cost_red,
        )
    )
    design = calc["design"]
    tooling = calc["cad_tooling"]

    tavily = run_pipe_research(
        outer_diameter_mm=od_mm,
        pressure_bar=pressure_bar,
        sdr=float(design["sdr"]),
        material_grade=str(design["material_grade"]),
        custom_query=query,
        depth=depth,
        max_results=max_results,
    )

    passport["stages"]["research"] = {
        "status": "done" if tavily["ok"] else "error",
        "owner": "tavily-research",
        "placeholder": False,
        "data": {
            "material_grade": design["material_grade"],
            "standard": design["standard"],
            "sdr": design["sdr"],
            "min_wall_mm": design["nominal_wall_mm"],
            "target_wall_mm": design["target_wall_mm"],
            "shrinkage_pct": tooling["shrinkage_compensation_pct"],
            "required_tests": [
                "Hydrostatic pressure test (ISO 1167, 20C / 100h)",
                "Melt flow rate (MFR, ISO 1133)",
                "Density & carbon black dispersion (ISO 18553)",
            ],
            "engine": tavily["engine"],
            "search_depth": tavily["search_depth"],
            "retrieved_at": tavily["retrieved_at"],
            "queries": tavily["queries"],
            "summary": tavily["summary"],
            "citations": tavily["citations"],
            "sources": tavily["sources"],
            "errors": tavily["errors"],
        },
    }
    if save:
        save_passport(passport)
    return passport


def _plate_summary(part: dict[str, Any]) -> str:
    min_x, min_y, max_x, max_y = part["bbox_mm"]
    return (
        f"{part['name']}: {max_x - min_x:.0f} x {max_y - min_y:.0f} x {part['thickness_mm']:g} mm, "
        f"{len(part['holes'])} holes, {len(part['cutouts'])} cut-outs, {part['volume_mm3']:.0f} mm3"
    )


def refresh_plate_part(passport: dict[str, Any]) -> str | None:
    """Re-read the plate's DXF when its file changed since the last read.

    Args:
        passport: Material Passport; updated in place and saved when the part changed.

    Returns:
        A log message when the part was refreshed or the new DXF could not be read, else None.
        A DXF that fails to parse keeps the previous part and is not retried until it changes again.
    """
    data = passport["stages"]["cad"].get("data") or {}
    if data.get("part_type") != "plate":
        return None
    try:
        mtime = os.stat(data["dxf_path"]).st_mtime_ns
    except OSError:
        return None
    if mtime == data.get("dxf_mtime"):
        return None
    data["dxf_mtime"] = mtime
    try:
        part = part_from_dxf(data["dxf_path"], data["part"]["thickness_mm"], data["part"]["name"])
    except (OSError, ValueError, KeyError) as exc:
        save_passport(passport)
        return f"Part DXF changed but could not be read ({exc}); keeping the previous part"
    data["part"] = part
    data["bom"] = [_plate_summary(part)]
    save_passport(passport)
    return f"Part DXF changed, 3D Part view refreshed: {data['bom'][0]}"


def submit_plate_part(passport: dict[str, Any], cad_payload: dict[str, Any]) -> dict[str, Any]:
    """Attach a flat plate part (CadCraft DXF + thickness) to the passport for the 3D Part view.

    The ISO 4065 pipe checks do not apply to a plate, so Design Check records only that the
    geometry loaded. Pipe order fields and tooling dimensions are left unchanged.
    """
    dxf_path = str(cad_payload["dxf_path"])
    part = part_from_dxf(dxf_path, float(cad_payload["thickness_mm"]), cad_payload.get("name"))
    tool_name = str(cad_payload.get("tool", "solidcraft"))
    summary = _plate_summary(part)
    passport["stages"]["cad"] = {
        "status": "done",
        "owner": tool_name,
        "placeholder": False,
        "data": {
            "tool": tool_name,
            "cad_file_path": str(cad_payload.get("cad_file_path", dxf_path)),
            "dxf_path": dxf_path,
            "dxf_mtime": os.stat(dxf_path).st_mtime_ns,
            "part_type": "plate",
            "part": part,
            "bom": [summary],
        },
    }
    passport["stages"]["design_check"] = {
        "status": "done",
        "gate": "Gate 1 (Design Engineer)",
        "approved_by": None,
        "retries": int(passport["stages"]["design_check"].get("retries", 0)),
        "data": {
            "passed": True,
            "checks": [{"item": "Part geometry loaded", "passed": True, "detail": summary}],
            "feedback": None,
            "note": "ISO 4065 pipe checks do not apply to a plate part.",
        },
    }
    save_passport(passport)
    return passport


def submit_cad_design(passport: dict[str, Any], cad_payload: dict[str, Any]) -> dict[str, Any]:
    """Attach real SolidCraft 3D / CadCraft 2D dimensions to the passport and run Design Check."""
    if cad_payload.get("part_type") == "plate":
        return submit_plate_part(passport, cad_payload)
    order_cfg = passport["order"]
    od_mm = float(cad_payload.get("pipe_od_mm", order_cfg.get("outer_diameter_mm", 110.0)))
    pressure_bar = float(cad_payload.get("pressure_bar", order_cfg.get("pressure_bar", 16.0)))
    order_cfg["outer_diameter_mm"] = od_mm
    order_cfg["pressure_bar"] = pressure_bar
    if "order_id" in cad_payload:
        order_cfg["order_id"] = str(cad_payload["order_id"])

    calc = calculate_pipe_design(
        PipeOrder(
            outer_diameter_mm=od_mm,
            pressure_bar=pressure_bar,
            design_life_years=int(order_cfg.get("design_life_years", 50)),
            target_cost_reduction_pct=float(order_cfg.get("target_cost_reduction_pct", 10.0)),
        )
    )
    expected_wall = float(calc["design"]["nominal_wall_mm"])
    expected_gap = float(calc["cad_tooling"]["die_mandrel_gap_mm"])
    expected_sleeve = float(calc["cad_tooling"]["vacuum_sizing_sleeve_id_mm"])

    wall_mm = float(cad_payload.get("nominal_wall_mm", expected_wall))
    gap_mm = float(cad_payload.get("die_mandrel_gap_mm", expected_gap))
    sleeve_mm = float(cad_payload.get("vacuum_sizing_sleeve_id_mm", expected_sleeve))
    tool_name = str(cad_payload.get("tool", "solidcraft"))

    checks = [
        {
            "item": f"ISO 4065 min wall & SDR {calc['design']['sdr']}",
            "passed": wall_mm >= expected_wall - 0.05,
            "detail": f"CAD {wall_mm:.2f} mm vs ISO min {expected_wall:.2f} mm",
        },
        {
            "item": "Die/mandrel draw-down gap",
            "passed": abs(gap_mm - expected_gap) <= 0.6,
            "detail": f"CAD {gap_mm:.2f} mm vs expected {expected_gap:.2f} mm",
        },
        {
            "item": "Vacuum sleeve thermal shrinkage",
            "passed": sleeve_mm >= od_mm * 1.018,
            "detail": f"CAD {sleeve_mm:.2f} mm vs expected {expected_sleeve:.2f} mm (+{calc['cad_tooling']['shrinkage_compensation_pct']}%)",
        },
    ]
    all_passed = all(c["passed"] for c in checks)
    prev_retries = int(passport["stages"]["design_check"].get("retries", 0))

    passport["stages"]["cad"] = {
        "status": "done",
        "owner": tool_name,
        "placeholder": False,
        "data": {
            "tool": tool_name,
            "cad_file_path": str(cad_payload.get("cad_file_path", cad_payload.get("dxf_path", "model.step"))),
            "pipe_od_mm": od_mm,
            "nominal_wall_mm": wall_mm,
            "die_outer_diameter_mm": float(cad_payload.get("die_outer_diameter_mm", calc["cad_tooling"]["die_outer_diameter_mm"])),
            "mandrel_diameter_mm": float(cad_payload.get("mandrel_diameter_mm", calc["cad_tooling"]["mandrel_diameter_mm"])),
            "die_mandrel_gap_mm": gap_mm,
            "vacuum_sizing_sleeve_id_mm": sleeve_mm,
            "bom": cad_payload.get("bom", passport["stages"]["cad"]["data"].get("bom", [])),
        },
    }
    passport["stages"]["design_check"] = {
        "status": "done" if all_passed else "retry",
        "gate": "Gate 1 (Design Engineer)",
        "approved_by": None,
        "retries": prev_retries if all_passed else prev_retries + 1,
        "data": {
            "passed": all_passed,
            "checks": checks,
            "feedback": None if all_passed else "; ".join(c["detail"] for c in checks if not c["passed"]),
        },
    }
    save_passport(passport)
    return passport


def approve_gate1(passport: dict[str, Any], approver: str = "Design Engineer") -> dict[str, Any]:
    dc = passport["stages"]["design_check"]
    dc["status"] = "approved"
    dc["approved_by"] = approver
    save_passport(passport)
    return passport


def run_process_planner(
    passport: dict[str, Any],
    throughput_kg_per_hr: float = 300.0,
    saw_length_m: float | None = None,
) -> dict[str, Any]:
    """Compute Recipe v0 via mass balance, ISO marking string, and Trial Plan."""
    order_cfg = passport["order"]
    od_mm = float(order_cfg.get("outer_diameter_mm", 110.0))
    pressure_bar = float(order_cfg.get("pressure_bar", 16.0))
    life_years = int(order_cfg.get("design_life_years", 50))
    cost_red = float(order_cfg.get("target_cost_reduction_pct", 10.0))
    cut_len = float(saw_length_m if saw_length_m is not None else order_cfg.get("saw_length_m", 6.0))

    calc = calculate_pipe_design(
        PipeOrder(
            outer_diameter_mm=od_mm,
            pressure_bar=pressure_bar,
            design_life_years=life_years,
            target_cost_reduction_pct=cost_red,
        )
    )
    design = calc["design"]
    mass_kg_m = float(design["economics"]["target_mass_kg_per_m"])

    # Mass-balance haul-off speed: v (m/min) = throughput (kg/hr) / (mass_kg_m * 60)
    raw_haul_off = throughput_kg_per_hr / max(0.1, mass_kg_m * 60.0)
    # Apply prior Learning knowledge base offset if available for this grade
    lessons = load_knowledge_base()
    applied_lesson: str | None = None
    offset_pct = 0.0
    for entry in reversed(lessons):
        if entry.get("material_grade") == design["material_grade"]:
            offset_pct = float(entry.get("haul_off_offset_pct", 0.0))
            applied_lesson = str(entry.get("lesson", ""))
            break

    haul_off_m_per_min = round(max(0.45, min(2.4, raw_haul_off * (1.0 + offset_pct / 100.0))), 2)
    screw_rpm = round(throughput_kg_per_hr / 4.2, 1)
    batch_code = f"BATCH-{time.strftime('%Y%m%d')}"
    marking_text = (
        f"ATOMLINE {design['material_grade']} DN{int(od_mm)} "
        f"SDR{int(design['sdr']) if float(design['sdr']).is_integer() else design['sdr']} "
        f"PN{int(pressure_bar)} ISO 4427 {batch_code}"
    )

    recipe_v0 = {
        "version": "v0",
        "order_id": order_cfg.get("order_id", f"ORD-{int(od_mm)}-PN{int(pressure_bar)}"),
        "material_grade": design["material_grade"],
        "outer_diameter_mm": od_mm,
        "nominal_wall_mm": design["nominal_wall_mm"],
        "target_wall_mm": design["target_wall_mm"],
        "max_ovality_mm": design["tolerances"]["max_ovality_mm"],
        "throughput_kg_per_hr": throughput_kg_per_hr,
        "mass_kg_per_m": mass_kg_m,
        "haul_off_speed_m_per_min": haul_off_m_per_min,
        "screw_rpm": screw_rpm,
        "melt_temp_c": 205.0,
        "vacuum_bar": -0.35,
        "cooling_water_temp_c": 18.0,
        "saw_length_m": cut_len,
        "marking_text": marking_text,
        "applied_learning_offset_pct": offset_pct,
        "applied_lesson": applied_lesson,
    }

    trial_plan = {
        "ramp_profile_m_per_min": [
            round(max(0.42, haul_off_m_per_min * 0.45), 2),
            round(max(0.65, haul_off_m_per_min * 0.78), 2),
            haul_off_m_per_min,
        ],
        "pass_limits": {
            "min_wall_mm": design["nominal_wall_mm"],
            "max_wall_mm": round(design["target_wall_mm"] + 0.35, 2),
            "max_ovality_mm": design["tolerances"]["max_ovality_mm"],
            "max_surface_defects": 0,
            "melt_temp_range_c": [195.0, 220.0],
        },
        "simulated_lab_tests": [
            "Hydrostatic pressure test (ISO 1167, simulated)",
            "Melt flow index & density (simulated)",
            "Carbon black dispersion (simulated)",
        ],
    }

    passport["stages"]["process_planner"] = {
        "status": "done",
        "data": {
            "recipe": recipe_v0,
            "trial_plan": trial_plan,
        },
    }
    passport["stages"]["trial"]["status"] = "pending"
    passport["stages"]["trial"]["approved_by"] = None
    save_passport(passport)
    return passport


def run_trial_simulation(
    passport: dict[str, Any],
    simulate_v0_tweak: bool = True,
) -> dict[str, Any]:
    """Run Trial v0 -> v1 with ramp-up telemetry and clearly labeled simulated lab tests."""
    pp_data = passport["stages"]["process_planner"].get("data")
    if not pp_data:
        passport = run_process_planner(passport)
        pp_data = passport["stages"]["process_planner"]["data"]

    recipe_v0 = dict(pp_data["recipe"])
    limits = pp_data["trial_plan"]["pass_limits"]
    rounds: list[dict[str, Any]] = []

    # Round 1 (v0): optionally demonstrate a realistic v0 -> v1 tuning iteration
    if simulate_v0_tweak:
        measured_wall_v0 = round(float(recipe_v0["target_wall_mm"]) + 0.44, 2)
        measured_ovality_v0 = round(float(limits["max_ovality_mm"]) * 0.42, 2)
        rounds.append({
            "round": 1,
            "recipe_version": "v0",
            "haul_off_speed_m_per_min": recipe_v0["haul_off_speed_m_per_min"],
            "vacuum_bar": recipe_v0["vacuum_bar"],
            "measured_wall_mm": measured_wall_v0,
            "measured_ovality_mm": measured_ovality_v0,
            "surface_defects": 0,
            "passed": False,
            "diagnosis": f"Wall {measured_wall_v0} mm exceeded upper trial band {limits['max_wall_mm']} mm (excess resin).",
            "tweak_applied": "Increased haul-off speed +3.5% and deepened vacuum to -0.40 bar -> Recipe v1.",
        })
        recipe_final = dict(recipe_v0)
        recipe_final["version"] = "v1"
        recipe_final["haul_off_speed_m_per_min"] = round(
            min(2.4, float(recipe_v0["haul_off_speed_m_per_min"]) * 1.035), 2
        )
        recipe_final["vacuum_bar"] = -0.40
    else:
        recipe_final = dict(recipe_v0)

    # Final passing round
    measured_wall_ok = round(float(recipe_final["target_wall_mm"]) + 0.03, 2)
    measured_ovality_ok = round(float(limits["max_ovality_mm"]) * 0.28, 2)
    melt_ok = limits["melt_temp_range_c"][0] <= float(recipe_final["melt_temp_c"]) <= limits["melt_temp_range_c"][1]
    hydro_pass = measured_wall_ok >= float(limits["min_wall_mm"]) and melt_ok

    lab_tests = {
        "simulated": True,
        "note": "Lab test results are rule-based simulations for digital-twin validation.",
        "hydrostatic_pressure_test": {
            "passed": hydro_pass,
            "rule": f"min_wall ({measured_wall_ok} mm) >= {limits['min_wall_mm']} mm and melt_temp ({recipe_final['melt_temp_c']} C) in range",
        },
        "melt_flow_and_density": {"passed": True, "density_kg_m3": 956.0},
        "carbon_black_dispersion": {"passed": True, "grade": "Grade 1 (ISO 18553)"},
    }

    rounds.append({
        "round": len(rounds) + 1,
        "recipe_version": recipe_final["version"],
        "haul_off_speed_m_per_min": recipe_final["haul_off_speed_m_per_min"],
        "vacuum_bar": recipe_final["vacuum_bar"],
        "measured_wall_mm": measured_wall_ok,
        "measured_ovality_mm": measured_ovality_ok,
        "surface_defects": 0,
        "passed": hydro_pass,
        "diagnosis": "All ultrasonic, ovality, camera, and simulated hydrostatic checks passed.",
        "tweak_applied": None,
    })

    passport["stages"]["trial"] = {
        "status": "done",
        "gate": "Gate 2 (QA Head)",
        "approved_by": None,
        "rounds": rounds,
        "data": {
            "final_recipe": recipe_final,
            "ramp_profile_m_per_min": pp_data["trial_plan"]["ramp_profile_m_per_min"],
            "lab_tests": lab_tests,
            "ready_for_gate2": hydro_pass,
        },
    }
    save_passport(passport)
    return passport


def approve_gate2(passport: dict[str, Any], approver: str = "QA Head") -> dict[str, Any]:
    trial = passport["stages"]["trial"]
    if not trial.get("data"):
        passport = run_trial_simulation(passport)
        trial = passport["stages"]["trial"]
    trial["status"] = "approved"
    trial["approved_by"] = approver
    golden = trial["data"]["final_recipe"]
    passport["stages"]["production"] = {
        "status": "running",
        "golden_recipe_locked": True,
        "data": {
            "golden_recipe": golden,
            "locked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "locked_by": approver,
        },
    }
    save_passport(passport)
    return passport


def record_learning_lesson(
    passport: dict[str, Any],
    shift_report: dict[str, Any],
) -> dict[str, Any]:
    """Summarize shift performance and persist a lesson for the next order."""
    prod = passport["stages"]["production"].get("data") or {}
    golden = prod.get("golden_recipe") or {}
    grade = str(golden.get("material_grade", "PE100-Blend-15R"))
    resin_saved_kg = float(shift_report.get("resin_saved_kg", 0.0))
    scrap_pct = float(shift_report.get("scrap_pct", 0.0))

    lesson_entry = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "order_id": shift_report.get("order_id", passport["order"]["order_id"]),
        "material_grade": grade,
        "haul_off_offset_pct": 1.0,
        "resin_saved_kg": resin_saved_kg,
        "scrap_pct": scrap_pct,
        "lesson": f"For {grade}, start haul-off +1.0% above baseline mass-balance to reach target wall faster (saved {resin_saved_kg:.2f} kg resin, {scrap_pct:.1f}% scrap).",
    }

    kb = load_knowledge_base()
    kb.append(lesson_entry)
    save_knowledge_base(kb[-25:])

    passport["stages"]["production"]["status"] = "done"
    passport["stages"]["learning"] = {
        "status": "done",
        "data": {
            "latest_lesson": lesson_entry,
            "knowledge_base_count": len(kb[-25:]),
        },
    }
    save_passport(passport)
    return passport


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AtomLine Material Passport pipeline helper")
    parser.add_argument("--run-research", action="store_true", help="Run live Tavily research for Stage 1 and save passport.json")
    parser.add_argument("--query", type=str, default=None, help="Optional custom Tavily query")
    parser.add_argument("--depth", choices=("basic", "advanced"), default="advanced")
    parser.add_argument("--max-results", type=int, default=5)
    args = parser.parse_args()

    passport = load_passport()
    if args.run_research:
        passport = run_research_stage(passport, query=args.query, depth=args.depth, max_results=args.max_results)
    print(json.dumps(passport["stages"]["research"], indent=2))
