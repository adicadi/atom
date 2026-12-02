# Atom

**From Spec to Production** — Atom (`atom`) is an open-source, plugin-based AI agent platform and manufacturing workbench (**AtomLine**) built for the **Accel AI Innovate: Berlin - Hackathon** (2 December, Factory Berlin Mitte, set by Accel).

Atom connects open models served on **Nebius Token Factory** with modular engineering tools so an order moves end-to-end across **Research → 2D/3D CAD (CadCraft & SolidCraft) → Design Check → Process Planning → Trial & QA → Live 3D Production → Learning** inside one unified Material Passport.

- **Website:** https://atomline.vercel.app
- **Web App Preview:** https://atom-app-woad.vercel.app
- **Live 3D Factory Twin:** https://atomline.vercel.app/factory

## Built for Accel AI Innovate: Berlin - Hackathon

- **Event:** Accel AI Innovate: Berlin - Hackathon (2 December, Factory Berlin Mitte, Rheinsberger Str. 76/77, 10115 Berlin)
- **Focus:** Industrial AI agents from customer specification and CAD drafting to automated engineering checks, recipe optimization, and live 3D production-line monitoring using open models on Nebius Token Factory.

## Architecture

Atom is built on an **everything-is-a-plugin** architecture powered by [Cordis](https://github.com/cordiverse/cordis), whose design is described in [_A Programming Paradigm for Spatiotemporal Composability_](https://arxiv.org/abs/2608.25512).

- **Atom Workbench (`apps/web`, `apps/cli`)** — Multi-agent chat, session history, tool sandboxing, and right-sidebar CAD + factory views.
- **2D & 3D CAD (`packages/experimental/cadcraft`, `packages/experimental/solidcraft`)** — Interactive 2D DXF drafting and parametric 3D solid modeling directly inside the workspace.
- **Engineering & Flange Design (`flange-agent/`)** — Standards-checked mechanical design runs with deterministic calculations, reports, and CAD handoff.
- **AtomLine 3D Factory (`atomline/`)** — 7-stage Material Passport pipeline, ISO 4065 / ISO 4427 extrusion engineering, 3D point-cloud anomaly inspection, and live Three.js factory visualization.

## AtomLine

**AtomLine is a team of AI agents that take a factory's new order from spec to stable production**: they research the standard, draft the 2D drawing in CadCraft, build the 3D part in SolidCraft, tune the recipe and run the line, with a person approving each step. It runs in Atom.

Website: [atomline.vercel.app](https://atomline.vercel.app) · Hosted Atom: [atom-app-woad.vercel.app](https://atom-app-woad.vercel.app)

### 1. Order to drawing

You describe the part in the chat. The agent drafts it in CadCraft, live in the sidebar, and saves it as a DXF.

![Atom chat beside CadCraft, showing the agent's 120 × 80 mm mounting plate with a centre bore and four corner holes](atomline/website/public/product/1-cadcraft-2d-drawing.png)

### 2. Drawing to 3D part

The same agent brings the drawing into SolidCraft and builds the solid part on an editable timeline.

![SolidCraft showing the extruded 3D mounting plate with its bore and holes, the model browser and the history timeline](atomline/website/public/product/2-solidcraft-3d-part.png)

### 3. Recipe to production

AtomLine takes the approved recipe to the line and watches it: wall thickness, haul-off speed, scrap and resin saved.

![Atom chat beside the AtomLine 3D factory dashboard with the extrusion line, wall thickness, haul-off speed, good and scrap counts and resin saved](atomline/website/public/product/3-atomline-3d-factory.png)

### 4. The line simulation

An HDPE pipe extrusion line with a seven-stage Material Passport (research, CAD, design check, planner, trial, production, learning) and human approval gates. It also runs entirely in the browser on the website.

![AtomLine line simulation: 3D extrusion line, Material Passport with the Gate 1 approval, alerts, activity log, wall thickness, haul-off speed, good and scrap counts and the ISO 4065 wall tolerance band](atomline/screenshots/4-atomline-line-simulation.png)

The factory line and its data are simulated. Run it locally with `pnpm atomline`, which starts the factory bridge and dashboard at `http://127.0.0.1:8765` and Atom at `http://127.0.0.1:3080` ([details](atomline/README.md)).

## Status

Atom is under active development and iterating rapidly. **Breaking changes may occur between versions.**

Review the [safety notice](SAFETY.md) before running the project.

## Run from source

Clone the repository and build locally (requires Node.js `^24.22.3 || >=26.13.1` and `pnpm`):

```sh
git clone https://github.com/adicadi/atom.git
cd atom
pnpm install
pnpm run build
pnpm atom web
```

`pnpm run build` prepares the repository artifacts. `pnpm atom web` starts the Web UI at `http://127.0.0.1:3080` and opens it in your default browser. Pass `--no-open` to run the server without opening a browser. See the [Web UI guide](docs/user/guide/index.md).

To launch the local AtomLine 3D Factory bridge alongside the workbench:

```sh
pnpm run atomline
```

You can also run one-off headless tasks from source with your configured model provider API key:

```sh
pnpm atom --profile headless "your task"
```

## Development

Start with the [development guide](docs/development.md) and [architecture documentation](docs/architecture.md).

`pnpm run dev:web` builds, serves, and rebuilds client bundles on source edits in one terminal, and `make help` lists the matching Make targets for Web and Desktop.

## AI agent policy

This repository is maintained in **English only** for AI agents and documentation workflows. Any agent or AI tool working in this codebase must follow [AGENTS.md](AGENTS.md):

- Do not read Chinese files or Chinese documentation (`README.zh.md`, `*.zh.md`).
- Do not create, edit, or maintain Chinese READMEs or Chinese documentation.

## License

[MIT](LICENSE)

## Credits

- Built upon [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) by DeepSeek AI.
- Powered by [Cordis](https://github.com/cordiverse/cordis) for spatiotemporal plugin composability.
- Integrates [SolidCraft](https://github.com/tangency-labs/solidcraft) for parametric 3D CAD and CadCraft for 2D DXF drafting.
- Third-party dependencies and their licenses are disclosed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
