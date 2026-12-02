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
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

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
        self.lock = threading.Lock()
        self._last_segment_time = time.time()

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
            }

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


DASHBOARD_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>AtomLine — Live Factory Telemetry</title>
  <style>
    :root { color-scheme: dark; --bg: #0d1117; --card: #161b22; --border: #30363d; --text: #e6edf3; --muted: #8b949e; --accent: #58a6ff; --ok: #3fb950; --warn: #d29922; --crit: #f85149; }
    * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
    body { margin: 0; padding: 24px; background: var(--bg); color: var(--text); max-width: 1080px; margin-inline: auto; }
    header { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 20px; border-bottom: 1px solid var(--border); padding-bottom: 14px; }
    h1 { margin: 0; font-size: 20px; font-weight: 600; }
    .badges { display: flex; gap: 8px; flex-wrap: wrap; }
    .badge { padding: 4px 10px; border-radius: 999px; font-size: 12px; border: 1px solid var(--border); background: var(--card); color: var(--muted); }
    .badge strong { color: var(--text); }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; margin-bottom: 20px; }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }
    .label { font-size: 12px; color: var(--muted); margin-bottom: 6px; }
    .value { font-size: 26px; font-weight: 600; letter-spacing: -0.02em; }
    .sub { font-size: 12px; color: var(--muted); margin-top: 4px; }
    .panel { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 16px; margin-bottom: 16px; }
    .panel h2 { margin: 0 0 12px; font-size: 14px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }
    .alert { padding: 10px 12px; border-radius: 8px; margin-bottom: 8px; border-left: 3px solid var(--warn); background: rgba(210,153,34,0.1); }
    .alert.critical { border-left-color: var(--crit); background: rgba(248,81,73,0.12); }
    .alert-title { font-weight: 600; font-size: 13px; }
    .alert-rec { font-size: 12px; color: var(--muted); margin-top: 4px; }
    .controls { display: flex; gap: 8px; flex-wrap: wrap; }
    button { background: #21262d; color: var(--text); border: 1px solid var(--border); padding: 8px 12px; border-radius: 8px; cursor: pointer; font-size: 13px; }
    button:hover { border-color: var(--accent); }
    button.primary { background: #1f6feb; border-color: #388bfd; }
    button.danger { background: rgba(248,81,73,0.18); border-color: var(--crit); color: #ffb3ad; }
    .ok { color: var(--ok); }
    .muted { color: var(--muted); font-size: 13px; }
  </style>
</head>
<body>
  <header>
    <h1>AtomLine — HDPE Pipe Factory Digital Twin</h1>
    <div class="badges">
      <span class="badge">Simulator: <strong id="sim">-</strong></span>
      <span class="badge">Order: <strong id="order">-</strong></span>
      <span class="badge">Mode: <strong id="mode">-</strong></span>
      <span class="badge">Robot: <strong id="robot">-</strong></span>
    </div>
  </header>

  <section class="grid">
    <div class="card">
      <div class="label">Wall Thickness (Ultrasonic)</div>
      <div class="value"><span id="wall">-</span> mm</div>
      <div class="sub">Target: <span id="targetWall">-</span> mm | ISO Min: <span id="minWall">-</span> mm</div>
    </div>
    <div class="card">
      <div class="label">Haul-Off Speed</div>
      <div class="value"><span id="speed">-</span> m/min</div>
      <div class="sub">Screw: <span id="rpm">-</span> RPM | Load: <span id="load">-</span>%</div>
    </div>
    <div class="card">
      <div class="label">Production (Good / Scrap)</div>
      <div class="value"><span id="good" class="ok">0</span> / <span id="scrap">0</span></div>
      <div class="sub">Total: <span id="total">0</span> segments | Ovality: <span id="ovality">-</span> mm</div>
    </div>
    <div class="card">
      <div class="label">Resin Saved</div>
      <div class="value ok"><span id="resinKg">0</span> kg</div>
      <div class="sub">Savings: $<span id="resinUsd">0.00</span></div>
    </div>
  </section>

  <section class="panel">
    <h2>Live Alerts &amp; Recommendations</h2>
    <div id="alerts"><div class="muted">All parameters within ISO tolerance.</div></div>
  </section>

  <section class="panel">
    <h2>Operator &amp; Demo Controls</h2>
    <div class="controls">
      <button onclick="cmd({action:'inject_fault', wall_drift_mm:0.85})">Inject Wall Drift (+0.85 mm)</button>
      <button class="primary" onclick="cmd({action:'set_haul_off_speed', value:1.28, approved:true})">Approve Haul-Off Fix (1.28 m/min)</button>
      <button class="danger" onclick="cmd({action:'inject_fault', defect:'surface_bubble'})">Inject Surface Defect</button>
      <button class="danger" onclick="cmd({action:'reject_part', approved:true})">Robot Reject to Scrap</button>
      <button onclick="cmd({action:'clear_fault'})">Clear Faults</button>
      <button onclick="changeover160()">Changeover → 160 mm</button>
      <button onclick="cmd({action:'set_mode', mode:'closed_loop'})">Mode: Closed Loop</button>
      <button onclick="cmd({action:'set_mode', mode:'advisory'})">Mode: Advisory</button>
    </div>
  </section>

  <section class="panel">
    <h2>Live AI &amp; Operator Activity Log</h2>
    <div id="activity"><div class="muted">Waiting for Atom or operator actions…</div></div>
  </section>

  <script>
    async function cmd(body) {
      await fetch('/command', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(body) });
      refresh();
    }
    async function changeover160() {
      await fetch('/recipe', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({
        order_id: 'ORD-160-PN16', outer_diameter_mm: 160, nominal_wall_mm: 14.55, target_wall_mm: 14.94, screw_rpm: 75.5, haul_off_speed_m_per_min: 0.81
      })});
      refresh();
    }
    async function refresh() {
      try {
        const d = await (await fetch('/telemetry')).json();
        document.getElementById('sim').textContent = d.simulator;
        document.getElementById('order').textContent = d.order_id;
        document.getElementById('mode').textContent = d.mode;
        document.getElementById('robot').textContent = d.live.robot_action;
        document.getElementById('wall').textContent = d.live.measured_wall_mm;
        document.getElementById('targetWall').textContent = d.spec.target_wall_mm;
        document.getElementById('minWall').textContent = d.spec.nominal_wall_mm;
        document.getElementById('speed').textContent = d.live.haul_off_speed_m_per_min;
        document.getElementById('rpm').textContent = d.live.screw_rpm;
        document.getElementById('load').textContent = d.live.motor_load_pct;
        document.getElementById('good').textContent = d.counters.good_segments;
        document.getElementById('scrap').textContent = d.counters.scrap_segments;
        document.getElementById('total').textContent = d.counters.total_segments;
        document.getElementById('ovality').textContent = d.live.measured_ovality_mm;
        document.getElementById('resinKg').textContent = d.counters.resin_saved_kg;
        document.getElementById('resinUsd').textContent = d.counters.resin_saved_usd.toFixed(2);
        const alertsEl = document.getElementById('alerts');
        if (!d.alerts.length) {
          alertsEl.innerHTML = '<div class="muted">All parameters within ISO tolerance.</div>';
        } else {
          alertsEl.innerHTML = d.alerts.map(a =>
            `<div class="alert ${a.severity}"><div class="alert-title">[${a.code}] ${a.message}</div><div class="alert-rec">Recommendation: ${a.recommendation}</div></div>`
          ).join('');
        }
        const actEl = document.getElementById('activity');
        const log = d.activity_log || [];
        if (!log.length) {
          actEl.innerHTML = '<div class="muted">Waiting for Atom or operator actions…</div>';
        } else {
          actEl.innerHTML = log.map(e =>
            `<div class="sub" style="padding:4px 0;border-bottom:1px solid var(--border)"><strong style="color:${e.source === 'atom' ? 'var(--accent)' : 'var(--text)'}">[${e.time}] [${e.source.toUpperCase()}]</strong> ${e.message}</div>`
          ).join('');
        }
      } catch (e) {}
    }
    refresh();
    setInterval(refresh, 1000);
  </script>
</body>
</html>
"""


def make_handler(ctrl: AtomLineController) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, code: int, data: dict[str, Any]) -> None:
            body = json.dumps(data, indent=2).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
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
                self._send_html(200, DASHBOARD_HTML)
            elif self.path == "/telemetry":
                self._send_json(200, ctrl.get_telemetry())
            elif self.path == "/shift-report":
                self._send_json(200, ctrl.get_shift_report())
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
