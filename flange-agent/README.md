# Flange Research & Design-Test Agent

Turns a customer request for a custom pipe flange (blind, cover or adapter), given as text, photo or sketch, into a **validated
design spec** with status `READY_FOR_CAD` or `NEEDS_HUMAN`. It comes with a test report, a cost breakdown, cited sources and the
full iteration log.

* **Model:** NVIDIA Nemotron 3.5 Super VL, served by Nebius Token Factory and selected in DeepSeek Harness / Atom.
* **Frontend:** the DSH web UI. You chat in the conversation, and a live loop dashboard sits in the right-sidebar Browser tab.
  The final HTML card is delivered with `present`.
* **Rule:** every number comes from deterministic Python tools (standard tables, company data, checks). The model reads,
  plans, drafts and revises; it never supplies numbers from memory.
* CAD handoff (CADCraft, `cadcraft-integration` branch of the atom repo) is **out of scope**. `final.json` is the handoff
  artifact.

## Flow

```
INTAKE ─► CLARIFY ─► COMPANY DOCS ─► RESEARCH ─► DRAFT v1 ─► TEST ─┬─► all pass ─► OUTPUT (READY_FOR_CAD)
 (VL)    (ask if P/T/DN/       (prefer            (tables,        (6 checks +   │
          medium missing)       company data)      Tavily,         intake guard)  └─► {test, measured, limit, fix_hint}
                                                   Feynman)                            ─► Nemotron revises (max 5 rounds)
                                                                                         ─► still failing: NEEDS_HUMAN
```

| Check | What it computes |
|---|---|
| `standard_conformance` | EN 1092-1:2018 Type 05 row for the DN/PN. K, n, L and bolt must match exactly. D, d1 and the EN 1514-1 gasket are compared. C may be exceeded but not undercut. Also checks the ASME B16.5 pattern for adapters. |
| `plate_thickness` | UG-34: `t = d·sqrt(C·P/(S·E) + 1.9·W·hG/(S·E·d³)) + CA`, for operating and gasket-seating loads. `d = G`, from the Appendix 2 effective gasket width. `S = Rp0.2(T) / company SF`. Checked on C − f1, because EN 1092-1 C includes the raised face. |
| `bolt_load` | `Wm1 = H + Hp`, `Wm2 = π·b·G·y`, `Am = max(Wm1/Sb, Wm2/Sa)` against `n·As` (ISO 898-1). Also checks the bolt class temperature limit and adapter bolting. |
| `geometry_rules` | Hole-to-edge distance, ligament between any two holes (including two-pattern adapters), raised face and gasket against the hole circle, ISO 273 hole fit, plate stock thickness (finish + 2 × machining allowance) and machine envelope. |
| `material_check` | Grade allowed for the medium (company rules), temperature limits, restricted grades (e.g. S235JR), corrosion allowance, gasket against medium and temperature, stock on hand, EN 10204 3.1 certificate. |
| `cost` | Disc-minus-holes mass × €/kg, plus cutting, turning and drilling time × machine rate (with setup spread over the quantity), plus certificate cost. |
| `intake_consistency` | The model may not lower P/T or change the DN, medium or quantity to make a test pass. |

## Layout

```
flange_agent/        MCP server + deterministic core
  server.py          18 MCP tools + workflow instructions for the model (MCP server instructions)
  checks/            the six checks + runner
  standards*.py      curated public tables with source URLs (flag: verify against licensed standard)
  company.py         company pack loader + BM25 search
  research.py        Tavily, Feynman CLI wrapper, record_fact with provenance validation
  workflow.py        rounds, 5-round cap, finalize
  report.py          final.json, HTML card, markdown summary, status gate
  dashboard.py       live loop dashboard (http://127.0.0.1:8790, next free port if taken)
company_pack/        FICTIONAL sample company: materials, plate stock, machines, rules, suppliers, past designs (JSON + PDF)
benchmark/           10 requests + runner (single-shot vs loop, tokens, cost)
dsh/                 generated Atom/DSH overlay (provider + MCP server + sidebar browser)
scripts/             overlay generator, past-design generator, MCP smoke test, model list
tests/               pytest (hand-checked UG-34, rules, status gate, provenance)
```

## Setup

```powershell
cd <atom repo>\flange-agent
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev,claude]"
copy .env.example .env      # fill NEBIUS_API_KEY, TAVILY_API_KEY
.venv\Scripts\python -m pytest -q
.venv\Scripts\python scripts\list_models.py        # confirm the exact Nemotron model id, then set NEBIUS_MODEL
.venv\Scripts\python scripts\make_dsh_overlay.py   # writes dsh\flange-agent.cordis.yml
```

Optional: install Feynman for `deep_research` with `irm https://feynman.is/install.ps1 | iex`. It needs Git Bash and its
own model provider (`feynman setup`). Without it, `deep_research` falls back to Tavily advanced search with confidence
capped at low.

### Run in DSH / Atom

```powershell
cd <atom repo>\flange-agent
.venv\Scripts\python scripts\launch_dsh.py                # Nemotron/Nebius; model keys come from .env
.venv\Scripts\python scripts\launch_dsh.py --claude-test  # Claude stand-in model (ANTHROPIC_API_KEY)
```

`launch_dsh.py` runs `pnpm atom --profile web` from the atom repo with the generated overlay. Open the session on the atom repo folder: `present`, `cadcraft_save` and the `flange-cad-drafter` skill all need paths inside the session working directory.

1. In the model picker, select **Nemotron 3.5 Super VL (Nebius)**.
2. Wait until the `mcp__flange__*` tools are listed, then ask, for example: *"20 blind flanges DN100 PN16 for cooling water,
   P265GH"*. You can also attach a sketch or photo.
3. Open the `dashboard_url` the agent posts in the right-sidebar **Browser** tab. It shows each round's failed checks, the fix
   applied and the re-test.
4. At the end the agent calls `present` with `report.html` and `final.json`. They open in Document Preview, and the same
   report is also served at `report_url`.

**Sidebar auto-open.** The overlay also loads the browser plugin `@deepseek-ai/dsh-flange-dashboard`, which lives in the atom repo at `packages/experimental/flange-dashboard`. When `start_flange_run` settles, the plugin opens the live loop dashboard in the right-sidebar Browser tab. When `finalize_flange_run` settles, it opens the report card the same way. It only opens for calls seen live, not for history replayed when a session reloads. Each tool row also has an "Open in sidebar" button. The dashboard defaults to port 8790, because AtomLine uses 8765; if 8790 is taken by another service, the server tries the next port.

To keep the setup across runs, merge the overlay's entries into `%USERPROFILE%\.dsh\profiles\web\cordis.patch.yml`.

DSH removes credential-like environment variables from MCP child processes. The server therefore reads `TAVILY_API_KEY`
and the other keys from `flange-agent/.env`.

## CAD hand-off (drawing for the later simulation stage)

`get_cad_handoff(run_id)` works only for a finalized READY_FOR_CAD run. From the validated spec it writes:
- `cad_handoff.json`: an explicit 2D drawing package. It holds the layers and every circle, line, polyline, hatch, dimension and text with exact mm coordinates, for the face view and for section A-A through two opposite holes. Hole positions come from the same geometry code the checks use. It also holds the title block, notes, verification counts, and an `engineering_basis` block of loads and allowables for the simulation.
- `<run>-reference.dxf` and `<run>-reference.png`, both rendered from the same entities.

The `flange-cad-drafter` skill (`.agents/skills/flange-cad-drafter` in the atom repo) is the CAD agent. It draws the package live in the CADCraft sidebar tab, checks its drawing against the verification counts, and saves `<run>-drawing.dxf` next to the report. CADCraft needs the session to be open in the web UI; it does not work in headless runs.

## Benchmark

```powershell
.venv\Scripts\python benchmark\run_benchmark.py                 # Nemotron on Nebius: single-shot vs loop, 10 requests
.venv\Scripts\python benchmark\run_benchmark.py --provider mock  # offline harness smoke test (NOT a model result)
```

Both modes get **identical tool context**: standard row, company rules, materials and stock, similar past designs. Only the
loop mode receives the structured test feedback. Pass means `READY_FOR_CAD`. Results go to `benchmark/results/<stamp>/`
(`results.json`, `summary.md`) with pass rate, rounds, tokens and USD per request. Prices come from
`NEBIUS_PRICE_INPUT_PER_M` and `NEBIUS_PRICE_OUTPUT_PER_M`; check them on tokenfactory.nebius.com.

The 10 requests are built to need real reasoning:

* switching material when the customer's preference is not allowed (S235JR for natural gas, 1.4404 in 40 °C seawater,
  carbon steel in caustic);
* gasket limits at 300 °C steam;
* stock limits that force a material change;
* a two-pattern EN/ASME adapter that needs an angular offset and a larger OD.

## Testing without API keys

| Piece | Keyless stand-in |
|---|---|
| Model (Claude API stand-in) | `benchmark\run_benchmark.py --provider anthropic` (official `anthropic` SDK, `claude-opus-5-5` at effort `high`, prompt caching, server-side refusal fallback). In DSH: `python scripts\launch_dsh.py --claude-test`, which adds the built-in `anthropic` route and makes it the default model. Needs `ANTHROPIC_API_KEY` in `.env`. Labelled "Claude stand-in, not Nemotron". |
| Model (benchmark) | Local Ollama model: `benchmark
un_benchmark.py --provider ollama --model flange-gemma3` (gemma3:4b with a 16k context, created via `ollama create`). Cost is reported as 0. |
| Model (agentic) | Claude subagents as the model under test through `benchmark\agent_step.py` (start / submit / finalize / summarize). They see the same prompt and context as the Nemotron benchmark. Results are labelled "stand-in, not Nemotron". |
| Driving the MCP server by hand | `scripts\mcp_call.py <tool> '<json>'` calls one tool over stdio. Run state lives on disk. |
| Web research | Without `TAVILY_API_KEY`, `web_research` falls back to Wikipedia's official search API. `fetch_source(url)` reads a known public page (e.g. the verified table URLs) and logs it, so `record_fact` can check values against the page. |
| Feynman | `~/.feynman/agent/models.json` points to Ollama (`qwen3:4b`). |
| Image intake | `scripts\make_sample_sketch.py` creates `benchmark\sample_inputs\customer_sketch_dn150.png`, a hand-sketch request with the temperature deliberately missing. |

## Data provenance and limits

* **EN 1092-1:2018 Type 05, EN 1514-1 IBC, ISO 273, ISO 898-1, ASME B16.5** come from public tables, with URLs in
  `flange_agent/standards_data.py`. They were verified on 2026-12-02.
  * EN 1092-1 Fig. 4 note: "Dimension C includes the raised face thickness."
  * f1 bands and ISO 273 M12–M16 are medium confidence because public sources disagree.
  * Every value is flagged *verify against licensed standard*.
* **Gasket m/y** come from ASME VIII-1 Table 2-5.1 as publicly reproduced. Non-asbestos fibre uses the legacy asbestos
  sheet rows as a proxy. PTFE has no row, so it also uses a proxy at low confidence; confirm both with the gasket
  manufacturer.
* **Material strengths** come from EN 10028-2 (16–40 mm band) and EN 10028-7 public tables, with sources in `materials.csv`.
  * Stainless grades have no public 20 °C plate value, so the 100 °C value is used below 100 °C (conservative).
  * 16Mo3 at 100–150 °C uses the 200 °C value.
  * S235JR derating is a stated company assumption.
* **UG-34 with company SF 1.5 is stricter than EN 1092-1 tables.** Standard Type 05 thicknesses often fail the gasket-seating
  case by about 1 mm, and the loop then thickens the flange; the mating dimensions stay unchanged. This is intentional
  conservatism of the screening method, tunable in `company_pack/rules.yaml`. Final pressure-equipment verification
  (EN 13445-3 / EN 1591-1 / PED) needs a qualified engineer.
* A centre bore (opening) triggers `NEEDS_HUMAN`, because UG-39 reinforcement is not implemented.
* All company data (prices, stock, machines, rules, jobs) is **fictional**.

## Why Nemotron (for the NVIDIA side challenge)

Nemotron does the agentic work, and it is not a chat layer.

* It reads photos and sketches with the VL model and extracts intake fields.
* It decides what to ask the user.
* It plans the research and tool calls across 18 tools.
* It turns company rules into a first draft.
* It interprets structured failures and fixes the right field: material, thickness, OD, gasket or pattern offset.
* It explains trade-offs against the customer's preference.

The deterministic tools keep it honest. The benchmark measures how much the tool loop adds over single-shot Nemotron, and the
cost per request on Nebius.
