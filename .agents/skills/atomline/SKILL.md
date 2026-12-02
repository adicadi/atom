---
name: atomline
description: Run the AtomLine 7-stage HDPE pipe factory pipeline (Material Passport, Research & CAD placeholders, Design Check Gate 1, Process Planner mass-balance Recipe v0, Trial Runner v0->v1 with slow-start ramp-up and simulated lab tests, QA Gate 2 Golden Recipe lock, live 3D Production monitoring, and Learning knowledge base) connected to http://127.0.0.1:8765. Use whenever the user asks about pipe orders, Material Passport stages, Process Planner, Trial runs, extrusion telemetry, wall thickness optimization, factory faults, order changeovers, or shift reports.
---

# AtomLine — 7-Stage HDPE Pipe Factory Orchestrator

Chain: `1. Research (placeholder) -> 2. CAD (placeholder) -> 3. Design Check [Gate 1] -> 4. Process Planner -> 5. Trial (v0->v1) [Gate 2] -> 6. Production -> 7. Learning`.

All stages share one **Material Passport** at `GET http://127.0.0.1:8765/passport`. Stages 1 (`research`) and 2 (`cad`) currently hold placeholder data until the Research + CadCraft team merges their outputs.

## Core rules

1. **Deterministic math only:** Never invent ISO wall thickness, SDR, tolerances, CAD tooling dimensions, or mass-balance haul-off speeds in your head. Always run `python3 /Users/adicadi/Aditya/Projects/deepseek-harness/atomline/pipe_engineering.py` or the `/pipeline/*` endpoints.
2. **Enforce human gates strictly:**
   - **Gate 1 (Design Engineer):** Before calling `/pipeline/gate1-approve` or `/pipeline/plan`, summarize the Design Check items (ISO 4065 wall/SDR, die gap, shrinkage sleeve) and wait for explicit user approval.
   - **Gate 2 (QA Head):** After `/pipeline/trial`, present the trial rounds (`v0 -> v1`), clearly state that hydrostatic/MFR/carbon-black lab tests are **simulated**, and wait for explicit user approval before calling `/pipeline/gate2-approve` to lock the Golden Recipe.
   - **Production Actuation (Advisory mode):** Before sending `set_haul_off_speed` or `reject_part` with `"approved": true`, explain the telemetry alert and resin/quality impact, and wait for operator approval unless the line is in `closed_loop` mode.
3. **Tag every call with `"source": "atom"`** so the live 3D dashboard (`http://127.0.0.1:8765`) highlights your actions in blue in the Activity Log.

## 7-Stage Orchestrator Playbook

### Inspect current Material Passport
```sh
curl -s http://127.0.0.1:8765/passport
```

### Stage 1 & 2 — Research & CAD (CadCraft 2D -> SolidCraft 3D -> AtomLine 3D)
- Read `stages.research` and `stages.cad` from `/passport` (or run `python3 /Users/adicadi/Aditya/Projects/deepseek-harness/atomline/pipe_engineering.py --od 110 --pressure 16 --life 50 --cost-reduction 10` for custom orders).
- Whenever the user asks for a **2D drawing** in **CadCraft**, finish the 2D DXF (`cadcraft_save`), then automatically bring it into **SolidCraft 3D** (`solidcraft_new_design` -> `solidcraft_insert_cadcraft_drawing` -> `solid.extrude` -> `solidcraft_measure` -> `solidcraft_save`). Saving the `.sc` design automatically transitions the sidebar to **AtomLine 3D**.
- After modeling the HDPE pipe / die / mandrel / vacuum sizing sleeve in **SolidCraft 3D** (or **CadCraft 2D**), link the CAD model directly into the Material Passport & live 3D factory (this also runs Stage 3 Design Check automatically and returns `retry` feedback if any dimension is out of ISO tolerance):
```sh
curl -s -X POST http://127.0.0.1:8765/passport/cad \
  -H 'Content-Type: application/json' \
  -d '{"source":"atom","tool":"solidcraft","cad_file_path":"pipe_110mm_sdr11.step","pipe_od_mm":110,"nominal_wall_mm":10.0,"die_mandrel_gap_mm":11.5,"vacuum_sizing_sleeve_id_mm":112.86}'
```
- To start a new order passport:
```sh
curl -s -X POST http://127.0.0.1:8765/passport/reset \
  -H 'Content-Type: application/json' \
  -d '{"source":"atom","order":{"order_id":"ORD-110-PN16","outer_diameter_mm":110,"pressure_bar":16,"saw_length_m":6}}'
```

### Stage 3 — Design Check & Gate 1 (Design Engineer)
- Verify `stages.design_check.data.checks` against the ISO 4065 calculator.
- Ask the user for **Gate 1 approval**, then record it:
```sh
curl -s -X POST http://127.0.0.1:8765/pipeline/gate1-approve \
  -H 'Content-Type: application/json' \
  -d '{"source":"atom","approver":"Design Engineer"}'
```

### Stage 4 — Process Planner (`Recipe v0`)
- Computes mass-balance haul-off speed (`throughput_kg_per_hr` -> `m/min`), screw RPM, saw length (`6 m` / `12 m`), ISO pipe marking string (`ATOMLINE PE100-...`), and Trial Plan, automatically applying any prior Learning offset from `atomline/knowledge_base.json`:
```sh
curl -s -X POST http://127.0.0.1:8765/pipeline/plan \
  -H 'Content-Type: application/json' \
  -d '{"source":"atom","throughput_kg_per_hr":300,"saw_length_m":6}'
```

### Stage 5 — Trial Runner (`v0 -> v1`) & Gate 2 (QA Head)
- Runs slow-start -> ramp-up on the 3D factory, executes `v0 -> v1` auto-tweak if needed, and runs **simulated** hydrostatic pressure / MFR / carbon-black lab checks:
```sh
curl -s -X POST http://127.0.0.1:8765/pipeline/trial \
  -H 'Content-Type: application/json' \
  -d '{"source":"atom","simulate_v0_tweak":true}'
```
- Present the trial report (explicitly noting lab tests are simulated) and ask the user for **Gate 2 QA approval**, then lock the **Golden Recipe** onto the live 3D production line:
```sh
curl -s -X POST http://127.0.0.1:8765/pipeline/gate2-approve \
  -H 'Content-Type: application/json' \
  -d '{"source":"atom","approver":"QA Head"}'
```

### Stage 6 — Live 3D Production Monitoring & Control
- Read live telemetry (`GET http://127.0.0.1:8765/telemetry`) and shift summary (`GET http://127.0.0.1:8765/shift-report`).
- Apply operator-approved speed tweaks or robotic scrap rejection:
```sh
curl -s -X POST http://127.0.0.1:8765/command \
  -H 'Content-Type: application/json' \
  -d '{"source":"atom","action":"set_haul_off_speed","value":1.28,"approved":true}'
```
```sh
curl -s -X POST http://127.0.0.1:8765/command \
  -H 'Content-Type: application/json' \
  -d '{"source":"atom","action":"reject_part","approved":true}'
```

### Stage 7 — Learning Loop (Next-Order Knowledge Base)
- At the end of a run, capture shift lessons into `atomline/knowledge_base.json` so the next order's Process Planner improves automatically:
```sh
curl -s -X POST http://127.0.0.1:8765/pipeline/learn \
  -H 'Content-Type: application/json' \
  -d '{"source":"atom"}'
```
