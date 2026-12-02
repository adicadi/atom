"""Step CLI so an external agent (e.g. a Claude stand-in) can be the model under test.

  python benchmark/agent_step.py start  --id B01 --model-label claude-haiku-stand-in
      -> creates a run, writes the exact benchmark prompt (same as run_benchmark.py) to a file, prints run_id + path
  python benchmark/agent_step.py submit --run <run_id> --spec <spec.json> --note "what changed"
      -> runs all deterministic checks, logs the round, prints structured feedback (max 5 rounds)
  python benchmark/agent_step.py finalize --run <run_id>
  python benchmark/agent_step.py summarize --label claude-haiku-stand-in
      -> single-shot pass rate (round 1) vs loop pass rate (final status) over all runs with that label
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "benchmark"))
os.environ.setdefault("FLANGE_RUNS_DIR", str(ROOT / "benchmark" / "results" / "runs"))

from flange_agent import config, store, workflow  # noqa: E402
from run_benchmark import SYSTEM, build_context, user_prompt  # noqa: E402

PROMPTS = ROOT / "benchmark" / "results" / "prompts"


def cmd_start(args) -> None:
    reqs = {r["id"]: r for r in json.loads((ROOT / "benchmark" / "requests.json").read_text(encoding="utf-8"))}
    req = reqs[args.id]
    run = store.new_run(req["text"], source=f"benchmark:{args.model_label}:{args.id}")
    ic = workflow.set_intake(run["run_id"], req["intake"])
    ctx = build_context(ic["intake"])
    PROMPTS.mkdir(parents=True, exist_ok=True)
    path = PROMPTS / f"{args.id}-{run['run_id']}.md"
    path.write_text(f"# SYSTEM\n{SYSTEM}\n\n# USER\n{user_prompt(req, ctx)}\n", encoding="utf-8")
    print(json.dumps({"run_id": run["run_id"], "prompt_file": str(path)}))


def cmd_submit(args) -> None:
    try:
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": f"cannot read spec JSON: {exc}"}))
        return
    res = workflow.submit_round(args.run, spec, args.note or "")
    keep = ("ok", "error", "round", "rounds_left", "all_passed", "feedback", "requires_human", "structural_errors", "next_step")
    print(json.dumps({k: res.get(k) for k in keep if k in res}, indent=1, default=str))


def cmd_finalize(args) -> None:
    out = workflow.finalize(args.run, [f"benchmark stand-in run"], "")
    print(json.dumps({"status": out["status"], "reasons": out["status_reasons"]}, indent=1))


def cmd_summarize(args) -> None:
    rows = []
    for run_meta in store.list_runs(limit=1000):
        src = run_meta["source"]
        if not src.startswith(f"benchmark:{args.label}:"):
            continue
        run = store.load(run_meta["run_id"])
        rounds = run["rounds"]
        if not rounds:
            continue
        first = rounds[0]
        rows.append(
            {
                "id": src.rsplit(":", 1)[1],
                "run_id": run["run_id"],
                "single_shot_pass": bool(first["all_passed"] and not first["requires_human"]),
                "loop_status": run["status"],
                "loop_pass": run["status"] == store.STATUS_READY,
                "rounds": len(rounds),
                "first_round_failures": [f["test"] for f in first["feedback"]],
                "last_round_failures": [f["test"] for f in rounds[-1]["feedback"]],
                "final_material": rounds[-1]["spec"].get("material"),
                "final_thickness_mm": rounds[-1]["spec"].get("thickness_mm"),
                "unit_cost_eur": next((r["details"].get("unit_cost_eur") for r in rounds[-1]["results"] if r["test"] == "cost"), None),
            }
        )
    rows.sort(key=lambda r: (r["id"], r["run_id"]))
    latest = {}
    for r in rows:
        latest[r["id"]] = r  # keep the newest run per request
    rows = list(latest.values())
    n = len(rows) or 1
    ss = sum(r["single_shot_pass"] for r in rows)
    lp = sum(r["loop_pass"] for r in rows)
    lines = [
        f"# Benchmark - {args.label}",
        "",
        "> Stand-in model used for testing without Nebius keys. **Not Nemotron.** Same prompt/context as run_benchmark.py; checks are the real deterministic tools.",
        "",
        "| Mode | Pass rate | Avg rounds |",
        "|---|---|---|",
        f"| single-shot (round 1) | {ss}/{len(rows)} ({ss / n * 100:.0f} %) | 1 |",
        f"| with test loop (max {config.MAX_ROUNDS}) | {lp}/{len(rows)} ({lp / n * 100:.0f} %) | {sum(r['rounds'] for r in rows) / n:.1f} |",
        "",
        "| Req | Single-shot | Loop status | Rounds | Round-1 failures | Final material / t | Unit cost EUR |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['id']} | {'PASS' if r['single_shot_pass'] else 'fail'} | {r['loop_status']} | {r['rounds']} | "
            f"{', '.join(f.split('.')[-1] for f in r['first_round_failures'])[:120]} | {r['final_material']} / {r['final_thickness_mm']} | "
            f"{round(r['unit_cost_eur'], 2) if r['unit_cost_eur'] else '-'} |"
        )
    md = "\n".join(lines)
    out = ROOT / "benchmark" / "results" / f"summary-{args.label}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")
    (out.with_suffix(".json")).write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(md + f"\n\nSaved {out}")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start")
    s.add_argument("--id", required=True)
    s.add_argument("--model-label", required=True)
    s = sub.add_parser("submit")
    s.add_argument("--run", required=True)
    s.add_argument("--spec", required=True)
    s.add_argument("--note", default="")
    s = sub.add_parser("finalize")
    s.add_argument("--run", required=True)
    s = sub.add_parser("summarize")
    s.add_argument("--label", required=True)
    args = ap.parse_args()
    {"start": cmd_start, "submit": cmd_submit, "finalize": cmd_finalize, "summarize": cmd_summarize}[args.cmd](args)


if __name__ == "__main__":
    main()
