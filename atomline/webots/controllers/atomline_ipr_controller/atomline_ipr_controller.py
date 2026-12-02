#!/usr/bin/env python3
"""AtomLine Webots controller for ipr_factory.wbt + local HTTP telemetry/control bridge.

Runs natively inside Webots when assigned as a controller in `ipr_factory.wbt`,
or runs in standalone digital-twin mode outside Webots (`--standalone`) for
headless demos and testing.

HTTP API (default http://127.0.0.1:8765):
  GET  /telemetry     - live line telemetry, wall thickness, defects, and alerts
  GET  /shift-report  - production totals, scrap rate, and resin savings
  POST /recipe        - load a locked Golden Recipe / perform order changeover
  POST /command       - apply bounded commands (set_haul_off_speed, reject_part,
                        set_mode, inject_fault, clear_fault)
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ATOMLINE_ROOT = Path(__file__).resolve().parents[3]
if str(ATOMLINE_ROOT) not in sys.path:
    sys.path.insert(0, str(ATOMLINE_ROOT))

from industrial_3d_datasets import (  # noqa: E402
    INDUSTRIAL_3D_CATALOG,
    generate_pipe_point_cloud,
)
from pipeline import (  # noqa: E402
    approve_gate1,
    approve_gate2,
    default_passport,
    load_passport,
    refresh_plate_part,
    record_learning_lesson,
    run_process_planner,
    run_research_stage,
    run_trial_simulation,
    save_passport,
    submit_cad_design,
)

try:
    from controller import Robot  # type: ignore[import-not-found]

    IN_WEBOTS = True
except ImportError:
    Robot = None
    IN_WEBOTS = False


# PLC-owned hard safety interlocks (AI cannot exceed these limits)
MIN_HAUL_OFF_M_MIN = 0.4
MAX_HAUL_OFF_M_MIN = 2.5
MIN_WALL_MARGIN_MM = 0.05
RESIN_COST_USD_PER_KG = 1.66


@dataclass
class LineState:
    mode: str = "advisory"  # shadow | advisory | closed_loop
    order_id: str = "ORD-110-PN16"
    outer_diameter_mm: float = 110.0
    nominal_wall_mm: float = 10.0
    target_wall_mm: float = 10.28
    baseline_wall_mm: float = 10.77
    wall_tol_plus_mm: float = 1.1
    max_ovality_mm: float = 2.2

    screw_rpm: float = 48.0
    haul_off_speed_m_per_min: float = 1.18
    target_haul_off_speed_m_per_min: float = 1.18
    melt_temp_c: float = 205.0
    vacuum_bar: float = -0.35
    cooling_water_temp_c: float = 18.0
    motor_load_pct: float = 68.0

    # Live measured signals
    measured_wall_mm: float = 10.28
    measured_ovality_mm: float = 0.65
    surface_defect_detected: bool = False
    defect_type: str | None = None

    # Fault injection flags for demos
    injected_wall_drift_mm: float = 0.0
    injected_defect: str | None = None
    injected_motor_spike_pct: float = 0.0

    # Counters & economics
    total_segments: int = 0
    good_segments: int = 0
    scrap_segments: int = 0
    resin_saved_kg: float = 0.0
    robot_reject_pending: bool = False
    robot_action: str = "idle"
    changeover_count: int = 0
    started_at: float = field(default_factory=time.time)
    shadow_log: list[dict[str, Any]] = field(default_factory=list)
    activity_log: list[dict[str, Any]] = field(default_factory=list)


class WebotsIprAdapter:
    """Optional bridge to Webots ipr_factory.wbt motors and sensors."""

    def __init__(self) -> None:
        self.robot = Robot() if IN_WEBOTS and Robot is not None else None
        self.timestep = int(self.robot.getBasicTimeStep()) if self.robot else 32
        self.conveyor_motor = None
        self.arm_motors: dict[str, Any] = {}
        self.distance_sensor = None

        if self.robot is None:
            return

        # Probe common ipr_factory.wbt device names without hard-crashing across Webots versions
        for name in ("belt_motor", "conveyor_motor", "motor"):
            dev = self.robot.getDevice(name)
            if dev is not None:
                self.conveyor_motor = dev
                try:
                    self.conveyor_motor.setPosition(float("inf"))
                except Exception:
                    pass
                break

        for name in ("base", "upperarm", "forearm", "wrist", "rotational_wrist"):
            dev = self.robot.getDevice(name)
            if dev is not None:
                self.arm_motors[name] = dev

        for name in ("distance sensor", "ds", "infrared", "sensor"):
            dev = self.robot.getDevice(name)
            if dev is not None:
                self.distance_sensor = dev
                try:
                    self.distance_sensor.enable(self.timestep)
                except Exception:
                    pass
                break

    def step(self) -> bool:
        if self.robot is not None:
            return self.robot.step(self.timestep) != -1
        time.sleep(0.1)
        return True

    def apply_conveyor_speed(self, haul_off_m_per_min: float) -> None:
        if self.conveyor_motor is not None:
            # Map m/min to Webots conveyor velocity (m/s scaled for visibility)
            velocity_m_s = max(0.05, min(1.0, haul_off_m_per_min / 6.0))
            try:
                self.conveyor_motor.setVelocity(velocity_m_s)
            except Exception:
                pass

    def trigger_robot_reject(self) -> None:
        if "base" in self.arm_motors:
            try:
                self.arm_motors["base"].setPosition(1.2)
            except Exception:
                pass

    def reset_robot_home(self) -> None:
        if "base" in self.arm_motors:
            try:
                self.arm_motors["base"].setPosition(0.0)
            except Exception:
                pass


class AtomLineController:
    def __init__(self, adapter: WebotsIprAdapter) -> None:
        self.adapter = adapter
        self.state = LineState()
        self.passport = load_passport()
        self.lock = threading.Lock()
        self._last_segment_time = time.time()
        self._ramp_steps: list[float] = []
        self._last_ramp_time = 0.0
        self._last_part_check = 0.0

    def _log_event(self, source: str, message: str) -> None:
        self.state.activity_log.insert(0, {
            "time": time.strftime("%H:%M:%S"),
            "source": source,
            "message": message,
        })
        del self.state.activity_log[20:]

    def _pipe_mass_kg_per_m(self, od_mm: float, wall_mm: float) -> float:
        r_out = (od_mm / 2.0) / 1000.0
        r_in = max(0.001, (od_mm - 2.0 * wall_mm) / 2.0) / 1000.0
        return math.pi * (r_out**2 - r_in**2) * 956.0

    def tick(self) -> None:
        with self.lock:
            s = self.state
            # Execute staged Trial slow-start -> ramp-up speed steps if active
            now = time.time()
            if now - self._last_part_check >= 1.0:
                self._last_part_check = now
                part_message = refresh_plate_part(self.passport)
                if part_message:
                    self._log_event("atom", part_message)
            if self._ramp_steps and (now - self._last_ramp_time) >= 1.5:
                self._last_ramp_time = now
                next_speed = self._ramp_steps.pop(0)
                s.target_haul_off_speed_m_per_min = max(MIN_HAUL_OFF_M_MIN, min(MAX_HAUL_OFF_M_MIN, next_speed))
            # Smoothly ramp haul-off speed toward target
            s.haul_off_speed_m_per_min += (
                s.target_haul_off_speed_m_per_min - s.haul_off_speed_m_per_min
            ) * 0.25
            self.adapter.apply_conveyor_speed(s.haul_off_speed_m_per_min)

            # Polymer draw-down relationship: faster haul-off -> thinner wall
            nominal_speed = max(0.5, min(2.2, 130.0 / s.outer_diameter_mm))
            speed_ratio = nominal_speed / max(0.2, s.haul_off_speed_m_per_min)
            noise = random.uniform(-0.04, 0.04)
            s.measured_wall_mm = round(
                s.target_wall_mm * speed_ratio + s.injected_wall_drift_mm + noise, 2
            )
            s.measured_ovality_mm = round(
                max(0.2, 0.65 + (0.35 if s.injected_defect == "ovality" else 0.0) + random.uniform(-0.05, 0.05)),
                2,
            )
            s.motor_load_pct = round(
                min(99.0, 64.0 + (s.screw_rpm * 0.12) + s.injected_motor_spike_pct + random.uniform(-0.8, 0.8)),
                1,
            )
            s.surface_defect_detected = s.injected_defect is not None
            s.defect_type = s.injected_defect

            # Complete one 1-meter pipe segment roughly every 2 seconds in simulation
            now = time.time()
            if now - self._last_segment_time >= 2.0:
                self._last_segment_time = now
                s.total_segments += 1
                if s.robot_reject_pending or (s.mode == "closed_loop" and s.surface_defect_detected):
                    s.scrap_segments += 1
                    s.robot_action = "diverting_to_scrap_bin"
                    self.adapter.trigger_robot_reject()
                    s.robot_reject_pending = False
                else:
                    s.good_segments += 1
                    s.robot_action = "placing_to_good_pallet"
                    self.adapter.reset_robot_home()
                    baseline_kg = self._pipe_mass_kg_per_m(s.outer_diameter_mm, s.baseline_wall_mm)
                    actual_kg = self._pipe_mass_kg_per_m(s.outer_diameter_mm, s.measured_wall_mm)
                    s.resin_saved_kg = round(s.resin_saved_kg + max(0.0, baseline_kg - actual_kg), 3)

    def get_telemetry(self) -> dict[str, Any]:
        with self.lock:
            s = self.state
            alerts: list[dict[str, str]] = []
            if s.measured_wall_mm > s.target_wall_mm + 0.35:
                suggested_speed = round(
                    min(MAX_HAUL_OFF_M_MIN, s.haul_off_speed_m_per_min * (s.measured_wall_mm / s.target_wall_mm)),
                    2,
                )
                alerts.append({
                    "severity": "warning",
                    "code": "WALL_OVER_TARGET",
                    "message": f"Wall thickness {s.measured_wall_mm} mm exceeds target {s.target_wall_mm} mm (wasting resin).",
                    "recommendation": f"Increase haul_off_speed_m_per_min to {suggested_speed}",
                })
            elif s.measured_wall_mm < s.nominal_wall_mm + MIN_WALL_MARGIN_MM:
                alerts.append({
                    "severity": "critical",
                    "code": "WALL_BELOW_MIN",
                    "message": f"Wall thickness {s.measured_wall_mm} mm is dangerously close to ISO minimum {s.nominal_wall_mm} mm.",
                    "recommendation": "Reduce haul-off speed immediately.",
                })
            if s.surface_defect_detected:
                alerts.append({
                    "severity": "critical",
                    "code": "SURFACE_DEFECT",
                    "message": f"Inspection camera detected defect: {s.defect_type}.",
                    "recommendation": "Command IPR robot arm to divert segment to scrap bin.",
                })
            if s.motor_load_pct > 85.0:
                alerts.append({
                    "severity": "warning",
                    "code": "PREDICTIVE_MAINTENANCE",
                    "message": f"Extruder/conveyor motor load elevated at {s.motor_load_pct}%.",
                    "recommendation": "Schedule heater band and screw wear inspection.",
                })

            return {
                "simulator": "webots-ipr_factory" if IN_WEBOTS else "standalone-ipr-twin",
                "mode": s.mode,
                "order_id": s.order_id,
                "spec": {
                    "outer_diameter_mm": s.outer_diameter_mm,
                    "nominal_wall_mm": s.nominal_wall_mm,
                    "target_wall_mm": s.target_wall_mm,
                    "max_ovality_mm": s.max_ovality_mm,
                },
                "live": {
                    "haul_off_speed_m_per_min": round(s.haul_off_speed_m_per_min, 2),
                    "screw_rpm": s.screw_rpm,
                    "measured_wall_mm": s.measured_wall_mm,
                    "measured_ovality_mm": s.measured_ovality_mm,
                    "motor_load_pct": s.motor_load_pct,
                    "surface_defect_detected": s.surface_defect_detected,
                    "defect_type": s.defect_type,
                    "robot_action": s.robot_action,
                },
                "counters": {
                    "total_segments": s.total_segments,
                    "good_segments": s.good_segments,
                    "scrap_segments": s.scrap_segments,
                    "resin_saved_kg": s.resin_saved_kg,
                    "resin_saved_usd": round(s.resin_saved_kg * RESIN_COST_USD_PER_KG, 2),
                },
                "alerts": alerts,
                "activity_log": list(s.activity_log),
                "passport": self.passport,
            }

    def get_passport(self) -> dict[str, Any]:
        with self.lock:
            return self.passport

    def get_pointcloud(self) -> dict[str, Any]:
        with self.lock:
            s = self.state
            return generate_pipe_point_cloud(
                outer_diameter_mm=s.outer_diameter_mm,
                measured_wall_mm=s.measured_wall_mm,
                target_wall_mm=s.target_wall_mm,
                ovality_mm=s.measured_ovality_mm,
                defect_type=s.defect_type,
            )

    def reset_passport(self, payload: dict[str, Any]) -> dict[str, Any]:
        source = str(payload.get("source", "operator"))
        with self.lock:
            self.passport = default_passport()
            if isinstance(payload.get("order"), dict):
                self.passport["order"].update(payload["order"])
            save_passport(self.passport)
            self._log_event(source, f"Reset Material Passport {self.passport['passport_id']}")
            return self.passport

    def pipeline_research(self, payload: dict[str, Any]) -> dict[str, Any]:
        source = str(payload.get("source", "operator"))
        query = payload.get("query")
        depth = str(payload.get("depth", "advanced"))
        max_results = int(payload.get("max_results", 5))
        with self.lock:
            snapshot = json.loads(json.dumps(self.passport))
        updated = run_research_stage(
            snapshot,
            query=str(query) if query else None,
            depth=depth,
            max_results=max_results,
            save=False,
        )
        with self.lock:
            self.passport["stages"]["research"] = updated["stages"]["research"]
            save_passport(self.passport)
            res = self.passport["stages"]["research"]
            n_cites = len((res.get("data") or {}).get("citations") or [])
            if res["status"] == "done":
                self._log_event(source, f"Tavily Research completed ({n_cites} ISO/material citations attached to Material Passport)")
            else:
                errs = "; ".join((res.get("data") or {}).get("errors") or ["unknown error"])
                self._log_event(source, f"Tavily Research failed: {errs}")
            return self.passport

    def submit_cad(self, payload: dict[str, Any]) -> dict[str, Any]:
        source = str(payload.get("source", "atom"))
        with self.lock:
            self.passport = submit_cad_design(self.passport, payload)
            cad_data = self.passport["stages"]["cad"]["data"]
            dc = self.passport["stages"]["design_check"]
            if cad_data.get("part_type") == "plate":
                self._log_event(source, f"Linked {cad_data['tool']} plate part: {cad_data['bom'][0]}")
                return self.passport
            # Immediately sync 3D factory pipe OD & wall spec to the submitted CAD model
            self.state.outer_diameter_mm = float(cad_data["pipe_od_mm"])
            self.state.nominal_wall_mm = float(cad_data["nominal_wall_mm"])
            self.state.target_wall_mm = round(self.state.nominal_wall_mm + 0.28, 2)
            self.state.order_id = str(self.passport["order"]["order_id"])
            status_label = "Design Check PASS (ready for Gate 1)" if dc["data"]["passed"] else f"Design Check RETRY: {dc['data']['feedback']}"
            self._log_event(source, f"Linked {cad_data['tool']} CAD ({cad_data['pipe_od_mm']} mm OD, {cad_data['nominal_wall_mm']} mm wall) -> {status_label}")
            return self.passport

    def gate1_approve(self, payload: dict[str, Any]) -> dict[str, Any]:
        source = str(payload.get("source", "operator"))
        approver = str(payload.get("approver", "Design Engineer"))
        with self.lock:
            self.passport = approve_gate1(self.passport, approver=approver)
            self._log_event(source, f"Gate 1 approved by {approver} (Design Check passed)")
            return self.passport

    def pipeline_plan(self, payload: dict[str, Any]) -> dict[str, Any]:
        source = str(payload.get("source", "operator"))
        throughput = float(payload.get("throughput_kg_per_hr", 300.0))
        saw_len = payload.get("saw_length_m")
        with self.lock:
            if self.passport["stages"]["design_check"]["status"] != "approved":
                return {"error": "Gate 1 (Design Engineer approval) is required before Process Planner."}
            self.passport = run_process_planner(
                self.passport,
                throughput_kg_per_hr=throughput,
                saw_length_m=float(saw_len) if saw_len is not None else None,
            )
            recipe = self.passport["stages"]["process_planner"]["data"]["recipe"]
            self._log_event(
                source,
                f"Process Planner generated Recipe v0: {recipe['haul_off_speed_m_per_min']} m/min, saw {recipe['saw_length_m']} m, mark '{recipe['marking_text']}'",
            )
            return self.passport

    def pipeline_trial(self, payload: dict[str, Any]) -> dict[str, Any]:
        source = str(payload.get("source", "operator"))
        simulate_tweak = bool(payload.get("simulate_v0_tweak", True))
        with self.lock:
            if self.passport["stages"]["design_check"]["status"] != "approved":
                return {"error": "Gate 1 (Design Engineer approval) is required before Trial."}
            self.passport = run_trial_simulation(self.passport, simulate_v0_tweak=simulate_tweak)
            trial_data = self.passport["stages"]["trial"]["data"]
            ramp = list(trial_data["ramp_profile_m_per_min"])
            final_recipe = trial_data["final_recipe"]
            # Physically ramp the 3D conveyor from slow start up to final trial speed
            self._ramp_steps = ramp + [float(final_recipe["haul_off_speed_m_per_min"])]
            self._last_ramp_time = 0.0
            self.state.haul_off_speed_m_per_min = ramp[0]
            self.state.target_haul_off_speed_m_per_min = ramp[0]
            self.state.screw_rpm = float(final_recipe["screw_rpm"])
            self.state.outer_diameter_mm = float(final_recipe["outer_diameter_mm"])
            self.state.nominal_wall_mm = float(final_recipe["nominal_wall_mm"])
            self.state.target_wall_mm = float(final_recipe["target_wall_mm"])
            self._log_event(
                source,
                f"Trial run completed ({len(self.passport['stages']['trial']['rounds'])} rounds, final {final_recipe['version']} @ {final_recipe['haul_off_speed_m_per_min']} m/min, simulated lab PASS) — ready for Gate 2",
            )
            return self.passport

    def gate2_approve(self, payload: dict[str, Any]) -> dict[str, Any]:
        source = str(payload.get("source", "operator"))
        approver = str(payload.get("approver", "QA Head"))
        with self.lock:
            if self.passport["stages"]["trial"]["status"] not in ("done", "approved"):
                return {"error": "Trial must pass before Gate 2 (QA Head approval)."}
            self.passport = approve_gate2(self.passport, approver=approver)
            golden = self.passport["stages"]["production"]["data"]["golden_recipe"]
            # Load locked Golden Recipe onto live 3D production line
            s = self.state
            s.order_id = str(golden["order_id"])
            s.outer_diameter_mm = float(golden["outer_diameter_mm"])
            s.nominal_wall_mm = float(golden["nominal_wall_mm"])
            s.target_wall_mm = float(golden["target_wall_mm"])
            s.screw_rpm = float(golden["screw_rpm"])
            s.target_haul_off_speed_m_per_min = max(
                MIN_HAUL_OFF_M_MIN, min(MAX_HAUL_OFF_M_MIN, float(golden["haul_off_speed_m_per_min"]))
            )
            s.injected_wall_drift_mm = 0.0
            s.injected_defect = None
            self._log_event(
                source,
                f"Gate 2 approved by {approver} — locked Golden Recipe {golden['version']} ({golden['order_id']}) onto live 3D line",
            )
            return self.passport

    def pipeline_learn(self, payload: dict[str, Any]) -> dict[str, Any]:
        source = str(payload.get("source", "operator"))
        report = self.get_shift_report()
        with self.lock:
            self.passport = record_learning_lesson(self.passport, report)
            lesson = self.passport["stages"]["learning"]["data"]["latest_lesson"]["lesson"]
            self._log_event(source, f"Learning saved to knowledge base: {lesson}")
            return self.passport

    def load_recipe(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            s = self.state
            s.order_id = str(payload.get("order_id", s.order_id))
            s.outer_diameter_mm = float(payload.get("outer_diameter_mm", s.outer_diameter_mm))
            s.nominal_wall_mm = float(payload.get("nominal_wall_mm", s.nominal_wall_mm))
            s.target_wall_mm = float(payload.get("target_wall_mm", s.target_wall_mm))
            s.screw_rpm = float(payload.get("screw_rpm", s.screw_rpm))
            req_speed = float(payload.get("haul_off_speed_m_per_min", s.target_haul_off_speed_m_per_min))
            s.target_haul_off_speed_m_per_min = max(MIN_HAUL_OFF_M_MIN, min(MAX_HAUL_OFF_M_MIN, req_speed))
            s.injected_wall_drift_mm = 0.0
            s.injected_defect = None
            s.changeover_count += 1
            source = str(payload.get("source", "operator"))
            self._log_event(source, f"Loaded Golden Recipe {s.order_id} ({s.outer_diameter_mm} mm OD, target wall {s.target_wall_mm} mm, haul-off {s.target_haul_off_speed_m_per_min} m/min)")
            return {"status": "recipe_loaded", "order_id": s.order_id, "changeover_count": s.changeover_count}

    def apply_command(self, payload: dict[str, Any]) -> dict[str, Any]:
        action = str(payload.get("action", ""))
        approved = bool(payload.get("approved", False))
        source = str(payload.get("source", "operator"))
        with self.lock:
            s = self.state
            if action == "set_mode":
                new_mode = str(payload.get("mode", ""))
                if new_mode not in ("shadow", "advisory", "closed_loop"):
                    return {"error": "mode must be shadow, advisory, or closed_loop"}
                s.mode = new_mode
                self._log_event(source, f"Switched deployment mode to {s.mode}")
                return {"status": "ok", "mode": s.mode}

            if action == "inject_fault":
                s.injected_wall_drift_mm = float(payload.get("wall_drift_mm", s.injected_wall_drift_mm))
                if "defect" in payload:
                    s.injected_defect = payload["defect"]
                if "motor_spike_pct" in payload:
                    s.injected_motor_spike_pct = float(payload["motor_spike_pct"])
                self._log_event(source, f"Injected fault (drift={s.injected_wall_drift_mm} mm, defect={s.injected_defect})")
                return {"status": "fault_injected"}

            if action == "clear_fault":
                s.injected_wall_drift_mm = 0.0
                s.injected_defect = None
                s.injected_motor_spike_pct = 0.0
                self._log_event(source, "Cleared active faults")
                return {"status": "fault_cleared"}

            # Actuation commands respect deployment safety mode
            if s.mode == "shadow":
                entry = {"timestamp": time.time(), "action": action, "payload": payload, "executed": False}
                s.shadow_log.append(entry)
                self._log_event(source, f"[Shadow] Logged suggestion: {action}")
                return {"status": "shadow_logged_only", "executed": False}

            if s.mode == "advisory" and not approved:
                self._log_event(source, f"[Blocked] Advisory approval required for {action}")
                return {"status": "approval_required", "executed": False, "message": "Operator approval required in advisory mode."}

            if action == "set_haul_off_speed":
                requested = float(payload["value"])
                clamped = max(MIN_HAUL_OFF_M_MIN, min(MAX_HAUL_OFF_M_MIN, requested))
                s.target_haul_off_speed_m_per_min = clamped
                self._log_event(source, f"Set haul-off speed to {clamped} m/min" + (" (PLC clamped)" if clamped != requested else ""))
                return {
                    "status": "applied",
                    "target_haul_off_speed_m_per_min": clamped,
                    "clamped_by_plc_interlock": clamped != requested,
                }

            if action == "reject_part":
                s.robot_reject_pending = True
                self._log_event(source, "Queued IPR robot arm to divert defective segment to scrap bin")
                return {"status": "applied", "robot_action": "queued_divert_to_scrap_bin"}

            return {"error": f"unknown action: {action}"}

    def get_shift_report(self) -> dict[str, Any]:
        with self.lock:
            s = self.state
            elapsed_min = round((time.time() - s.started_at) / 60.0, 2)
            scrap_pct = round((s.scrap_segments / s.total_segments) * 100.0, 2) if s.total_segments else 0.0
            return {
                "order_id": s.order_id,
                "mode": s.mode,
                "elapsed_minutes": elapsed_min,
                "total_segments": s.total_segments,
                "good_segments": s.good_segments,
                "scrap_segments": s.scrap_segments,
                "scrap_pct": scrap_pct,
                "current_wall_mm": s.measured_wall_mm,
                "target_wall_mm": s.target_wall_mm,
                "resin_saved_kg": s.resin_saved_kg,
                "resin_saved_usd": round(s.resin_saved_kg * RESIN_COST_USD_PER_KG, 2),
                "changeovers_completed": s.changeover_count,
                "shadow_suggestions_logged": len(s.shadow_log),
            }


DASHBOARD_PATH = Path(__file__).resolve().parents[3] / "dashboard.html"


def load_dashboard_html() -> str:
    if DASHBOARD_PATH.is_file():
        return DASHBOARD_PATH.read_text(encoding="utf-8")
    return "<!doctype html><html><body><h1>AtomLine bridge running</h1><p>dashboard.html not found.</p></body></html>"


def make_handler(ctrl: AtomLineController) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, code: int, data: dict[str, Any]) -> None:
            body = json.dumps(data, indent=2).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, code: int, html: str) -> None:
            body = html.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                self._send_html(200, load_dashboard_html())
            elif self.path == "/telemetry":
                self._send_json(200, ctrl.get_telemetry())
            elif self.path == "/shift-report":
                self._send_json(200, ctrl.get_shift_report())
            elif self.path == "/passport":
                self._send_json(200, ctrl.get_passport())
            elif self.path == "/pointcloud":
                self._send_json(200, ctrl.get_pointcloud())
            elif self.path == "/datasets":
                self._send_json(200, {"source": "https://github.com/jonathanwvd/awesome-industrial-datasets", "datasets": INDUSTRIAL_3D_CATALOG})
            else:
                self._send_json(404, {"error": "not found"})

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                self._send_json(400, {"error": "invalid JSON"})
                return
            if self.path == "/recipe":
                self._send_json(200, ctrl.load_recipe(payload))
            elif self.path == "/command":
                self._send_json(200, ctrl.apply_command(payload))
            elif self.path == "/passport/reset":
                self._send_json(200, ctrl.reset_passport(payload))
            elif self.path == "/pipeline/research":
                self._send_json(200, ctrl.pipeline_research(payload))
            elif self.path == "/passport/cad":
                self._send_json(200, ctrl.submit_cad(payload))
            elif self.path == "/pipeline/gate1-approve":
                self._send_json(200, ctrl.gate1_approve(payload))
            elif self.path == "/pipeline/plan":
                self._send_json(200, ctrl.pipeline_plan(payload))
            elif self.path == "/pipeline/trial":
                self._send_json(200, ctrl.pipeline_trial(payload))
            elif self.path == "/pipeline/gate2-approve":
                self._send_json(200, ctrl.gate2_approve(payload))
            elif self.path == "/pipeline/learn":
                self._send_json(200, ctrl.pipeline_learn(payload))
            else:
                self._send_json(404, {"error": "not found"})

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="AtomLine Webots ipr_factory controller")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--standalone", action="store_true", help="Run without Webots GUI")
    args, _ = parser.parse_known_args()

    adapter = WebotsIprAdapter()
    ctrl = AtomLineController(adapter)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(ctrl))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    mode_label = "Webots ipr_factory.wbt" if IN_WEBOTS and not args.standalone else "standalone digital-twin"
    print(f"[AtomLine] Running in {mode_label} mode; HTTP bridge at http://{args.host}:{args.port}", flush=True)

    try:
        while adapter.step():
            ctrl.tick()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
