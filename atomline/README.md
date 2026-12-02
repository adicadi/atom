# AtomLine — HDPE Pipe Factory Copilot + Webots `ipr_factory.wbt`

AtomLine connects **Atom** to Webots' premade **`ipr_factory.wbt`** production line (conveyor belt + sensors + IPR robotic arm) with deterministic ISO 4065 pipe engineering math and PLC-bounded safety interlocks.

## Files

- `pipe_engineering.py` — Deterministic ISO 4065 wall thickness, SDR selection, material economics, parametric CAD tooling dimensions (die/mandrel gap, vacuum sizing sleeve), and starting extrusion recipe.
- `webots/controllers/atomline_ipr_controller/atomline_ipr_controller.py` — Webots Python controller for `ipr_factory.wbt` that also exposes a local HTTP bridge (`http://127.0.0.1:8765`) for Atom. Supports both live Webots execution and `--standalone` digital-twin mode.
- `demo_run.py` — End-to-end demo script exercising order design, recipe loading, wall-thickness drift recovery, robotic scrap rejection, order changeover, and shift reporting.

## Quick start (one command)

Launch both the AtomLine Factory Dashboard (`http://127.0.0.1:8765`) and Atom Web UI (`http://127.0.0.1:3080`) together:

```sh
pnpm atomline
```

*(If Webots `ipr_factory.wbt` is already running on port `8765`, `pnpm atomline` automatically reuses it.)*

Then chat naturally in Atom—the `.agents/skills/atomline/SKILL.md` skill teaches Atom all ISO engineering commands, Gate 1/Gate 2 approvals, and factory bridge endpoints automatically.

### Manual standalone test

```sh
python3 atomline/webots/controllers/atomline_ipr_controller/atomline_ipr_controller.py --standalone
# in another terminal:
python3 atomline/demo_run.py
```

Or run just the ISO pipe calculator:

```sh
python3 atomline/pipe_engineering.py --od 110 --pressure 16 --life 50 --cost-reduction 10
```

## Using with Webots `ipr_factory.wbt`

1. Install Webots from [cyberbotics.com](https://cyberbotics.com/) (on macOS: `brew install --cask webots`).
2. Open Webots → **File → Open Sample World…** → `projects/robots/neuronics/ipr/worlds/ipr_factory.wbt`, then **File → Save World As…** inside `atomline/webots/worlds/atomline_ipr_factory.wbt`.
3. In the Webots Scene Tree, select the robot / conveyor controller node and set `controller` to `atomline_ipr_controller`.
4. Press **Play** in Webots. The controller starts `http://127.0.0.1:8765`, and you can control the 3D factory live from Atom or `python3 atomline/demo_run.py`.

## HTTP Bridge Endpoints (`http://127.0.0.1:8765`)

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/telemetry` | Live haul-off speed, wall thickness, ovality, defects, motor load, counters, and alerts |
| `POST` | `/recipe` | Load a Golden Recipe / execute order changeover |
| `POST` | `/command` | Apply `set_haul_off_speed`, `reject_part`, `set_mode` (`shadow` / `advisory` / `closed_loop`), `inject_fault`, `clear_fault` |
| `GET` | `/shift-report` | Production totals, scrap %, and resin savings (kg & USD) |
