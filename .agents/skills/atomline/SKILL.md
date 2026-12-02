---
name: atomline
description: Run the AtomLine HDPE pipe factory workflow (ISO 4065 pipe design, parametric CAD tooling, Golden Recipe loading, live telemetry monitoring, resin-saving haul-off adjustments, robotic scrap rejection, order changeovers, and shift reports) connected to the Webots ipr_factory.wbt HTTP bridge at http://127.0.0.1:8765. Use whenever the user asks about pipe orders, extrusion line telemetry, wall thickness optimization, factory faults, order changeovers, or shift reports.
---

# AtomLine — HDPE Pipe Factory Copilot

Use this workflow whenever the user mentions an HDPE pipe order, extrusion line telemetry, wall thickness drift, surface defects, order changeover, or shift reports.

## Core rules

1. **Deterministic math only:** Never calculate ISO wall thickness, SDR, tolerances, CAD tooling dimensions, or resin cost in your head. Always run `python3 atomline/pipe_engineering.py`.
2. **Enforce human approval gates:**
   - **Gate 1 (Design & CAD Tooling):** Present the calculated ISO 4065 spec, tolerances, economics, and CAD tooling dimensions (die OD, mandrel OD, die gap, vacuum sizing sleeve) and ask the user to approve before proceeding.
   - **Gate 2 (Golden Recipe):** Present the starting extrusion recipe and ask the user to approve before posting to `POST http://127.0.0.1:8765/recipe`.
   - **Production Actuation (Advisory mode):** Before sending `set_haul_off_speed` or `reject_part` with `"approved": true`, state the current telemetry, expected resin/quality impact, and wait for explicit operator approval unless the line is in `closed_loop` mode.
3. **Safety stays on the PLC/controller:** Never attempt to bypass speed bounds (`0.4–2.5 m/min`) or disable safety interlocks.
4. **Tag your actions:** Include `"source": "atom"` in `POST /recipe` and `POST /command` payloads so the live dashboard at `http://127.0.0.1:8765` highlights actions performed by Atom.

## Commands & HTTP endpoints (`http://127.0.0.1:8765`)

### Step 1 & 2 — Calculate ISO design, CAD tooling, and starting recipe
```sh
python3 /Users/adicadi/Aditya/Projects/deepseek-harness/atomline/pipe_engineering.py --od 110 --pressure 16 --life 50 --cost-reduction 10
```
Flags: `--od <mm>`, `--pressure <bar>`, `--life <years>`, `--cost-reduction <pct>`, `--crack-resistant`, `--no-recycled`.

### Step 3 — Load locked Golden Recipe / Order changeover
```sh
curl -s -X POST http://127.0.0.1:8765/recipe \
  -H 'Content-Type: application/json' \
  -d '{"source":"atom","order_id":"ORD-110-PN16","outer_diameter_mm":110,"nominal_wall_mm":10.0,"target_wall_mm":10.28,"screw_rpm":51.9,"haul_off_speed_m_per_min":1.18}'
```

### Step 4 — Inspect live telemetry & alerts
```sh
curl -s http://127.0.0.1:8765/telemetry
```

### Step 4 — Apply approved line commands
- Adjust haul-off speed (saves resin by keeping wall thickness close to minimum tolerance):
```sh
curl -s -X POST http://127.0.0.1:8765/command \
  -H 'Content-Type: application/json' \
  -d '{"source":"atom","action":"set_haul_off_speed","value":1.28,"approved":true}'
```
- Command IPR robot arm to divert defective segment to scrap bin:
```sh
curl -s -X POST http://127.0.0.1:8765/command \
  -H 'Content-Type: application/json' \
  -d '{"source":"atom","action":"reject_part","approved":true}'
```
- Switch deployment mode (`shadow`, `advisory`, or `closed_loop`):
```sh
curl -s -X POST http://127.0.0.1:8765/command \
  -H 'Content-Type: application/json' \
  -d '{"source":"atom","action":"set_mode","mode":"advisory"}'
```
- Demo fault injection / clearing:
```sh
curl -s -X POST http://127.0.0.1:8765/command \
  -H 'Content-Type: application/json' \
  -d '{"source":"atom","action":"inject_fault","wall_drift_mm":0.85}'
```

### Step 5 — Fetch Shift Report
```sh
curl -s http://127.0.0.1:8765/shift-report
```
