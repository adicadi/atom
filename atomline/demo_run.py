#!/usr/bin/env python3
"""End-to-end AtomLine demo client against the Webots ipr_factory HTTP bridge."""

from __future__ import annotations

import argparse
import json
import time
import urllib.request
from typing import Any

from pipe_engineering import PipeOrder, calculate_pipe_design


def http_json(url: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"} if data is not None else {},
        method="POST" if data is not None else "GET",
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run end-to-end AtomLine demo against Webots bridge")
    parser.add_argument("--base-url", default="http://127.0.0.1:8765")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")

    print("=== Step 1 & 2: ISO Design + Parametric CAD Tooling ===")
    design = calculate_pipe_design(PipeOrder(outer_diameter_mm=110.0, pressure_bar=16.0, design_life_years=50, target_cost_reduction_pct=10.0))
    print(json.dumps(design, indent=2))

    print("\n=== Step 3: Load Golden Recipe into ipr_factory controller ===")
    recipe = {
        "order_id": "ORD-110-PN16",
        "outer_diameter_mm": design["order"]["outer_diameter_mm"],
        "nominal_wall_mm": design["design"]["nominal_wall_mm"],
        "target_wall_mm": design["design"]["target_wall_mm"],
        "screw_rpm": design["starting_recipe"]["screw_rpm"],
        "haul_off_speed_m_per_min": design["starting_recipe"]["haul_off_speed_m_per_min"],
    }
    print(json.dumps(http_json(f"{base}/recipe", recipe), indent=2))

    print("\n=== Step 4a: Inject Wall-Thickness Drift (Resin Waste) & Advisory Approval ===")
    http_json(f"{base}/command", {"action": "inject_fault", "wall_drift_mm": 0.85})
    time.sleep(0.3)
    telem = http_json(f"{base}/telemetry")
    print("Telemetry alerts:", json.dumps(telem["alerts"], indent=2))

    unapproved = http_json(f"{base}/command", {"action": "set_haul_off_speed", "value": 1.28, "approved": False})
    print("Unapproved attempt:", json.dumps(unapproved))

    approved = http_json(f"{base}/command", {"action": "set_haul_off_speed", "value": 1.28, "approved": True})
    print("Approved adjustment:", json.dumps(approved))

    print("\n=== Step 4b: Inject Surface Defect & Trigger IPR Robot Scrap Rejection ===")
    http_json(f"{base}/command", {"action": "inject_fault", "defect": "surface_bubble"})
    time.sleep(0.2)
    print("Defect telemetry:", json.dumps(http_json(f"{base}/telemetry")["alerts"], indent=2))
    print("Robot reject:", json.dumps(http_json(f"{base}/command", {"action": "reject_part", "approved": True})))
    time.sleep(2.2)

    print("\n=== Step 4c: Order Changeover (110 mm -> 160 mm) ===")
    order_160 = calculate_pipe_design(PipeOrder(outer_diameter_mm=160.0, pressure_bar=16.0))
    changeover = http_json(f"{base}/recipe", {
        "order_id": "ORD-160-PN16",
        "outer_diameter_mm": 160.0,
        "nominal_wall_mm": order_160["design"]["nominal_wall_mm"],
        "target_wall_mm": order_160["design"]["target_wall_mm"],
        "screw_rpm": order_160["starting_recipe"]["screw_rpm"],
        "haul_off_speed_m_per_min": order_160["starting_recipe"]["haul_off_speed_m_per_min"],
    })
    print("Changeover result:", json.dumps(changeover))

    print("\n=== Step 5: Shift Report ===")
    print(json.dumps(http_json(f"{base}/shift-report"), indent=2))


if __name__ == "__main__":
    main()
