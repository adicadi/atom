"""Benchmark: Nemotron single-shot vs Nemotron + deterministic test loop.

Both modes get the IDENTICAL tool context (standard row, company rules, materials, stock,
past designs). The only difference: `loop` feeds back structured test failures and lets the
model revise up to 5 rounds; `single` tests the first draft once.

Pass = status READY_FOR_CAD (all checks pass, nothing needs human review).

  python benchmark/run_benchmark.py                      # live Nebius, both modes, all 10
  python benchmark/run_benchmark.py --modes loop --ids B01 B08
  python benchmark/run_benchmark.py --provider ollama --model flange-gemma3   # local model, no keys (test stand-in, not Nemotron)
  python benchmark/run_benchmark.py --provider mock      # offline harness smoke test (NOT a model result)
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

RESULTS = ROOT / "benchmark" / "results"
os.environ.setdefault("FLANGE_RUNS_DIR", str(RESULTS / "runs"))

from flange_agent import company, config, standards, store, workflow  # noqa: E402
from flange_agent.llm import ChatClient, Usage, extract_json  # noqa: E402
from flange_agent.server import get_spec_template  # noqa: E402

SYSTEM = """You are a senior flange design engineer. You design custom blind/cover/adapter pipe flanges.
Use ONLY numbers that appear in the provided TOOL CONTEXT (standard tables, company data). Never invent values.
Respect company rules (allowed materials per medium, corrosion allowance, gaskets, stock thicknesses).
Never change the confirmed design pressure, temperature, DN, medium or quantity.
Reply with ONE JSON object: the complete design spec following the template. No prose outside the JSON."""


def build_context(intake: dict) -> dict:
    dn, pn, T = int(intake["dn"]), int(intake["pn"]), float(intake["design_temperature_c"])
    std = standards.lookup(dn, pn)
    std.pop("facts", None)
    mkey, mrule = company.medium_rule(intake["medium"])
    mats = []
    for m in company.materials():
        y, basis = company.yield_at(m, T)
        sf = company.rules()["safety"]["plate_yield_safety_factor"]
        mats.append(
            {
                "grade": m["grade"],
                "family": m["family"],
                "yield_at_T_mpa": y,
                "allowable_S_mpa": round(y / sf, 1) if y else None,
                "temp_range_c": [m["temp_min_c"], m["temp_max_c"]],
                "price_eur_per_kg": m["price_eur_per_kg"],
                "stock_thickness_mm": sorted({r["thickness_mm"] for r in company.plate_stock() if r["grade"] == m["grade"] and (r.get("qty_plates") or 0) > 0}),
            }
        )
    rules = company.rules()
    ctx = {
        "standard": std,
        "medium_rule": {"class": mkey, **(mrule or {})},
        "materials": mats,
        "material_restrictions": rules.get("material_restrictions"),
        "gasket_limits": rules["gaskets"],
        "geometry_rules": rules["geometry"],
        "bolting": {k: {kk: v[kk] for kk in ("rp02_mpa_d_le_16", "rp02_mpa_d_gt_16", "max_temp_c")} for k, v in rules["bolting"]["property_classes"].items()},
        "certificate_required": rules["certificates"]["default_required"],
        "tolerance_rules": rules["tolerances"],
        "similar_past_designs": [
            {"job_id": d["job_id"], "status": d["status"], "lessons_learned": d["lessons_learned"],
             "spec": {k: d["spec"].get(k) for k in ("flange_type", "dn", "pn", "design_pressure_bar", "design_temperature_c", "medium", "material", "thickness_mm", "outer_diameter_mm", "corrosion_allowance_mm")} | {"gasket": d["spec"]["gasket"]["type"]}}
            for d in (h["data"] for h in company.search(f"DN{dn} PN{pn} {intake['medium']}", ["past_design"], 3))
        ],
        "spec_template": get_spec_template(),
    }
    ap = (intake.get("special_features") or {}).get("adapter_bolt_pattern")
    if ap:
        ctx["adapter_standard_row"] = standards.asme_row_from_text(ap)
    return ctx


def user_prompt(req: dict, ctx: dict) -> str:
    return (
        f"CUSTOMER REQUEST:\n{req['text']}\n\nCONFIRMED INTAKE:\n{json.dumps(req['intake'])}\n\n"
        f"TOOL CONTEXT:\n{json.dumps(ctx, default=str)}\n\nReturn design spec v1 as one JSON object."
    )


# --------------------------------------------------------------------------- mock drafter (offline only)

def mock_draft(intake: dict, ctx: dict) -> dict:
    """Naive drafter: copies the table row and the customer's material. Used only to test the harness."""
    row = ctx["standard"]["en1092_type05"]
    gasket = ctx["standard"].get("en1514_ibc_gasket") or {"d1": row["d1"] - 40, "d2": row["d1"] + 4}
    spec = copy.deepcopy(ctx["spec_template"]["template"])
    spec.update(
        {
            "flange_type": intake["flange_type"], "dn": intake["dn"], "pn": intake["pn"],
            "design_pressure_bar": intake["design_pressure_bar"], "design_temperature_c": intake["design_temperature_c"],
            "medium": intake["medium"], "material": intake.get("material_preference") or "P265GH",
            "outer_diameter_mm": row["D"], "thickness_mm": row["C"], "bolt_circle_mm": row["K"],
            "bolt_hole_count": row["n"], "bolt_hole_diameter_mm": row["L"], "bolt_size": row["bolt"],
            "quantity": intake["quantity"],
            "corrosion_allowance_mm": (intake.get("special_features") or {}).get("corrosion_allowance_mm", 1.0),
        }
    )
    spec["sealing_face"].update({"raised_face_diameter_mm": row["d1"], "raised_face_height_mm": row["f1"]})
    spec["gasket"].update({"inner_diameter_mm": gasket["d1"], "outer_diameter_mm": gasket["d2"]})
    if ctx.get("adapter_standard_row"):
        a = ctx["adapter_standard_row"]
        spec["adapter_pattern"] = {"standard": (intake.get("special_features") or {}).get("adapter_bolt_pattern"), "bolt_circle_mm": a["BC"], "bolt_hole_count": a["n"], "bolt_hole_diameter_mm": a["hole"], "bolt_size": a["bolt"], "bolt_property_class": "B7", "angular_offset_deg": 0}
    return spec


def mock_revise(spec: dict, feedback: list[dict], ctx: dict) -> dict:
    s = copy.deepcopy(spec)
    allowed = list((ctx["medium_rule"].get("allowed_materials") or {}))
    for f in feedback:
        t = f["test"]
        if "plate_thickness" in t or "stock_plate" in t:
            s["thickness_mm"] = float(s["thickness_mm"]) + 4
        elif "grade_allowed" in t or "restricted_grade" in t or "medium_specific" in t:
            s["material"] = allowed[0] if allowed else s["material"]
        elif "corrosion_allowance" in t and isinstance(f["limit"], (int, float)):
            s["corrosion_allowance_mm"] = f["limit"]
        elif "hole_to_edge" in t or "adapter_outer" in t:
            s["outer_diameter_mm"] = float(s["outer_diameter_mm"]) + 10
        elif "gasket_temperature" in t or "gasket_allowed" in t:
            s["gasket"]["type"] = (ctx["medium_rule"].get("allowed_gaskets") or ["spiral_wound_ss_graphite"])[-1]
        elif "min_ligament" in t and s.get("adapter_pattern"):
            s["adapter_pattern"]["angular_offset_deg"] = 180.0 / s["adapter_pattern"]["bolt_hole_count"]
    return s


# --------------------------------------------------------------------------- runner

def run_one(req: dict, mode: str, provider: str, client: ChatClient | None) -> dict:
    usage = Usage()
    run = store.new_run(req["text"], source=f"benchmark:{mode}")
    rid = run["run_id"]
    ic = workflow.set_intake(rid, req["intake"])
    if not ic["complete"]:
        return {"id": req["id"], "mode": mode, "error": "intake incomplete", "questions": ic["questions"]}
    ctx = build_context(ic["intake"])
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user_prompt(req, ctx)}]
    max_rounds = 1 if mode == "single" else config.MAX_ROUNDS
    cost0 = getattr(client, "cost_usd", None)
    t0 = time.perf_counter()
    spec, error, rounds = None, None, []
    for rnd in range(1, max_rounds + 1):
        try:
            if provider == "mock":
                spec = mock_draft(ic["intake"], ctx) if rnd == 1 else mock_revise(spec, rounds[-1]["feedback"], ctx)
                reply = json.dumps(spec)
            else:
                reply = client.chat(messages, usage)
                spec = extract_json(reply)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            break
        if spec is None:
            fb = [{"test": "spec_schema", "measured": "no JSON object found", "limit": "one JSON object", "fix_hint": "Reply with only the JSON spec."}]
            res = {"round": rnd, "all_passed": False, "feedback": fb, "summary": {}}
            store.update(rid, lambda r: r["rounds"].append({"round": rnd, "at": "", "change_note": "unparseable reply", "spec": {}, "changes": [], "all_passed": False, "summary": {}, "feedback": fb, "warnings": [], "requires_human": [], "structural_errors": ["no JSON"], "results": []}))
        else:
            res = workflow.submit_round(rid, spec, f"{mode} round {rnd}")
            if not res.get("ok"):
                error = res.get("error")
                break
        rounds.append(res)
        if res["all_passed"] and not res.get("requires_human"):
            break
        if mode == "loop" and rnd < max_rounds:
            # Anthropic: replay the full response content (thinking blocks unchanged); others: the text
            messages.append({"role": "assistant", "content": getattr(client, "last_assistant_content", None) or reply})
            messages.append({"role": "user", "content": "TEST FEEDBACK (deterministic checks):\n" + json.dumps({"failed": res["feedback"], "requires_human": res.get("requires_human", [])}, default=str) + "\nRevise the spec to fix every failure (change only what is needed). Return the complete spec as one JSON object."})
    fin = workflow.finalize(rid, ["benchmark run"], f"benchmark {req['id']} {mode}")
    prefix = "DEEPSEEK" if provider == "deepseek" else "NEBIUS"
    price_in = float(config.env(f"{prefix}_PRICE_INPUT_PER_M", "0.30" if prefix == "NEBIUS" else "0"))
    price_out = float(config.env(f"{prefix}_PRICE_OUTPUT_PER_M", "0.90" if prefix == "NEBIUS" else "0"))
    return {
        "id": req["id"],
        "mode": mode,
        "run_id": rid,
        "status": fin["status"],
        "passed": fin["status"] == store.STATUS_READY,
        "rounds": len(rounds),
        "failed_tests_first_round": [f["test"] for f in (rounds[0]["feedback"] if rounds else [])],
        "failed_tests_last_round": [f["test"] for f in (rounds[-1]["feedback"] if rounds else [])],
        "unit_cost_eur": next((r["details"].get("unit_cost_eur") for r in (store.load(rid)["rounds"][-1]["results"] if rounds else []) if r["test"] == "cost"), None),
        "prompt_tokens": usage.prompt_tokens,
        "completion_tokens": usage.completion_tokens,
        "llm_calls": usage.calls,
        "cost_usd": round(client.cost_usd - cost0, 6) if cost0 is not None else round(usage.cost_usd(price_in, price_out), 6),
        "wall_s": round(time.perf_counter() - t0, 1),
        "error": error,
    }


def summarize(rows: list[dict], provider: str, model: str) -> str:
    lines = [f"# Flange agent benchmark ({provider}: {model})", "", f"Generated {datetime.now(timezone.utc).isoformat(timespec='seconds')}", ""]
    if provider == "mock":
        lines += ["> **MOCK provider - deterministic heuristic drafter used to smoke-test the harness. Not a model result.**", ""]
    if provider == "anthropic":
        lines += [f"> **Claude stand-in ({model}) used until Nebius keys are available. Not Nemotron.** Cost from Anthropic list prices incl. prompt-cache reads/writes.", ""]
    if provider == "deepseek":
        lines += [f"> **DeepSeek stand-in ({model}) used until Nebius keys are available. Not Nemotron.** Cost uses DEEPSEEK_PRICE_*_PER_M from .env (0 if unset).", ""]
    if provider == "ollama":
        lines += [f"> **Local stand-in model ({model}) via Ollama - used for testing without API keys. Not Nemotron; cost shown as 0 (local).**", ""]
    lines += ["| Mode | Pass rate | Avg rounds | Tokens in/out (avg) | Cost/request (USD) | Avg wall s |", "|---|---|---|---|---|---|"]
    for mode in ("single", "loop"):
        rs = [r for r in rows if r["mode"] == mode and "status" in r]
        if not rs:
            continue
        n = len(rs)
        p = sum(r["passed"] for r in rs)
        lines.append(
            f"| {mode} | {p}/{n} ({p / n * 100:.0f} %) | {sum(r['rounds'] for r in rs) / n:.1f} | "
            f"{sum(r['prompt_tokens'] for r in rs) / n:.0f} / {sum(r['completion_tokens'] for r in rs) / n:.0f} | "
            f"{sum(r['cost_usd'] for r in rs) / n:.5f} | {sum(r['wall_s'] for r in rs) / n:.1f} |"
        )
    lines += ["", "| Req | Mode | Status | Rounds | First-round failures | Unit cost EUR | USD |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['id']} | {r['mode']} | {r.get('status', 'ERROR')} | {r.get('rounds', '-')} | {', '.join(r.get('failed_tests_first_round', []))[:140]} | {r.get('unit_cost_eur') and round(r['unit_cost_eur'], 2)} | {r.get('cost_usd', '-')} |")
    lines += ["", "Pass = READY_FOR_CAD: every deterministic check passes and nothing needs human review.", f"Prices: NEBIUS_PRICE_INPUT_PER_M={config.env('NEBIUS_PRICE_INPUT_PER_M', '0.30')}, NEBIUS_PRICE_OUTPUT_PER_M={config.env('NEBIUS_PRICE_OUTPUT_PER_M', '0.90')} USD per 1M tokens (verify on tokenfactory.nebius.com)."]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", choices=["nebius", "anthropic", "deepseek", "ollama", "mock"], default="nebius")
    ap.add_argument("--modes", nargs="+", default=["single", "loop"], choices=["single", "loop"])
    ap.add_argument("--ids", nargs="*")
    ap.add_argument("--model")
    args = ap.parse_args()
    reqs = json.loads((ROOT / "benchmark" / "requests.json").read_text(encoding="utf-8"))
    if args.ids:
        reqs = [r for r in reqs if r["id"] in args.ids]
    if args.provider == "nebius":
        client = ChatClient(model=args.model)
    elif args.provider == "anthropic":
        from flange_agent.llm_anthropic import AnthropicChatClient

        client = AnthropicChatClient(model=args.model)
    elif args.provider == "deepseek":
        client = ChatClient(base_url=config.env("DEEPSEEK_BASE_URL", "https://api.deepseek.com"), api_key=config.env("DEEPSEEK_API_KEY") or None, model=args.model or config.env("DEEPSEEK_MODEL", "deepseek-chat"), max_tokens=6000)
    elif args.provider == "ollama":
        client = ChatClient(base_url=config.env("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1"), api_key="ollama", model=args.model or config.env("OLLAMA_MODEL", "flange-gemma3"), max_tokens=3000)
    else:
        client = None
    model = client.model if client else "heuristic-mock"
    rows = []
    for req in reqs:
        for mode in args.modes:
            row = run_one(req, mode, args.provider, client)
            if args.provider == "ollama":
                row["cost_usd"] = 0.0  # local inference
            rows.append(row)
            print(f"{row['id']} {mode:6s} {row.get('status')} rounds={row.get('rounds')} usd={row.get('cost_usd')} {row.get('error') or ''}", flush=True)
    out = RESULTS / f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-{args.provider}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    md = summarize(rows, args.provider, model)
    (out / "summary.md").write_text(md, encoding="utf-8")
    print("\n" + md + f"\n\nSaved to {out}")


if __name__ == "__main__":
    main()
