# Benchmark results (2026-12-02)

Same 10 requests and the same tool context for every model. `single` tests the first draft once; `loop` feeds back the deterministic check failures for up to 5 rounds. Pass means READY_FOR_CAD. The two modes are independent model samples. Regenerate with `python benchmark/run_benchmark.py --provider nebius|anthropic`.

## Nemotron (target model) - flange agent benchmark (nebius: nvidia/Nemotron-3.5-Super-VL)

Generated 2026-12-02T13:27:01+00:00

| Mode | Pass rate | Avg rounds | Tokens in/out (avg) | Cost/request (USD) | Avg wall s |
|---|---|---|---|---|---|
| single | 0/10 (0 %) | 1.0 | 4354 / 5848 | 0.00657 | 16.0 |
| loop | 8/10 (80 %) | 3.6 | 16397 / 18652 | 0.02171 | 55.5 |

| Req | Mode | Status | Rounds | First-round failures | Unit cost EUR | USD |
|---|---|---|---|---|---|---|
| B01 | single | NEEDS_HUMAN | 1 | spec_schema | None | 0.006725 |
| B01 | loop | READY_FOR_CAD | 1 |  | 58.09 | 0.004752 |
| B02 | single | NEEDS_HUMAN | 1 | spec_schema | None | 0.006647 |
| B02 | loop | READY_FOR_CAD | 4 | spec_schema | 56.55 | 0.02197 |
| B03 | single | NEEDS_HUMAN | 1 | spec_schema | None | 0.006708 |
| B03 | loop | NEEDS_HUMAN | 5 | spec_schema | None | 0.033831 |
| B04 | single | NEEDS_HUMAN | 1 | spec_schema | None | 0.006639 |
| B04 | loop | READY_FOR_CAD | 5 | spec_schema | 102.61 | 0.032951 |
| B05 | single | NEEDS_HUMAN | 1 | plate_thickness.plate_thickness_behind_raised_face | 84.33 | 0.005333 |
| B05 | loop | READY_FOR_CAD | 2 | plate_thickness.plate_thickness_behind_raised_face | 92.8 | 0.008292 |
| B06 | single | NEEDS_HUMAN | 1 | spec_schema, spec_schema, spec_schema, spec_schema, spec_schema, spec_schema, spec_schema, spec_schema, spec_schema, spec_schema, spec_schem | None | 0.006707 |
| B06 | loop | READY_FOR_CAD | 3 | spec_schema | 170.83 | 0.019766 |
| B07 | single | NEEDS_HUMAN | 1 | spec_schema | None | 0.006728 |
| B07 | loop | READY_FOR_CAD | 5 | spec_schema | 280.47 | 0.029474 |
| B08 | single | NEEDS_HUMAN | 1 | spec_schema | None | 0.006796 |
| B08 | loop | READY_FOR_CAD | 4 | spec_schema | 93.81 | 0.021525 |
| B09 | single | NEEDS_HUMAN | 1 | spec_schema | None | 0.006702 |
| B09 | loop | NEEDS_HUMAN | 5 | spec_schema | None | 0.033801 |
| B10 | single | NEEDS_HUMAN | 1 | spec_schema | None | 0.006706 |
| B10 | loop | READY_FOR_CAD | 2 | spec_schema | 65.6 | 0.010697 |

Pass = READY_FOR_CAD: every deterministic check passes and nothing needs human review.
Prices: NEBIUS_PRICE_INPUT_PER_M=0.30, NEBIUS_PRICE_OUTPUT_PER_M=0.90 USD per 1M tokens (verify on tokenfactory.nebius.com).

## Claude stand-in (comparison) - flange agent benchmark (anthropic: claude-opus-5-5)

Generated 2026-12-02T12:43:17+00:00

> **Claude stand-in (claude-opus-5-5) used until Nebius keys are available. Not Nemotron.** Cost from Anthropic list prices incl. prompt-cache reads/writes.

| Mode | Pass rate | Avg rounds | Tokens in/out (avg) | Cost/request (USD) | Avg wall s |
|---|---|---|---|---|---|
| single | 6/10 (60 %) | 1.0 | 5454 / 5622 | 0.13971 | 51.9 |
| loop | 10/10 (100 %) | 1.3 | 8958 / 6230 | 0.13663 | 56.6 |

| Req | Mode | Status | Rounds | First-round failures | Unit cost EUR | USD |
|---|---|---|---|---|---|---|
| B01 | single | READY_FOR_CAD | 1 |  | 58.09 | 0.093066 |
| B01 | loop | READY_FOR_CAD | 1 |  | 58.16 | 0.072562 |
| B02 | single | READY_FOR_CAD | 1 |  | 56.92 | 0.117856 |
| B02 | loop | READY_FOR_CAD | 1 |  | 56.19 | 0.104124 |
| B03 | single | NEEDS_HUMAN | 1 | plate_thickness.plate_thickness_behind_raised_face | 108.17 | 0.150916 |
| B03 | loop | READY_FOR_CAD | 1 |  | 110.38 | 0.200034 |
| B04 | single | NEEDS_HUMAN | 1 | plate_thickness.plate_thickness_behind_raised_face | 96.21 | 0.122246 |
| B04 | loop | READY_FOR_CAD | 1 |  | 98.34 | 0.096386 |
| B05 | single | NEEDS_HUMAN | 1 | plate_thickness.plate_thickness_behind_raised_face | 84.33 | 0.160951 |
| B05 | loop | READY_FOR_CAD | 2 | plate_thickness.plate_thickness_behind_raised_face | 87.72 | 0.184255 |
| B06 | single | READY_FOR_CAD | 1 |  | 176.61 | 0.130676 |
| B06 | loop | READY_FOR_CAD | 1 |  | 176.61 | 0.090834 |
| B07 | single | READY_FOR_CAD | 1 |  | 273.56 | 0.125851 |
| B07 | loop | READY_FOR_CAD | 1 |  | 273.56 | 0.080513 |
| B08 | single | NEEDS_HUMAN | 1 | standard_conformance.adapter_hole_diameter | 93.82 | 0.203626 |
| B08 | loop | READY_FOR_CAD | 2 | standard_conformance.adapter_hole_diameter | 93.71 | 0.242378 |
| B09 | single | READY_FOR_CAD | 1 |  | 162.82 | 0.159211 |
| B09 | loop | READY_FOR_CAD | 1 |  | 159.12 | 0.12151 |
| B10 | single | READY_FOR_CAD | 1 |  | 69.04 | 0.132701 |
| B10 | loop | READY_FOR_CAD | 2 | standard_conformance.bolt_hole_diameter_L | 69.04 | 0.173679 |

Pass = READY_FOR_CAD: every deterministic check passes and nothing needs human review.
Prices: NEBIUS_PRICE_INPUT_PER_M=0.30, NEBIUS_PRICE_OUTPUT_PER_M=0.90 USD per 1M tokens (verify on tokenfactory.nebius.com).
