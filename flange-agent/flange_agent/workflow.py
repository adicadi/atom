"""Run-level workflow shared by the MCP server and the benchmark runner."""
from __future__ import annotations

import json

from . import checks, config, intake, report, store
from .facts import now_iso
from .spec import diff


def set_intake(run_id: str, fields: dict) -> dict:
    result = intake.validate(fields)

    def _apply(run: dict) -> None:
        run["intake"] = result["intake"]
        run["intake_check"] = {k: result[k] for k in ("complete", "questions", "assumptions", "suggestions")}
        run["status"] = store.STATUS_IN_PROGRESS if result["complete"] else store.STATUS_NEEDS_INPUT

    store.update(run_id, _apply)
    return result


def compact_feedback(result: dict) -> list[dict]:
    return [{k: f.get(k) for k in ("test", "measured", "limit", "unit", "comparison", "fix_hint")} for f in result["feedback"]]


def submit_round(run_id: str, spec: dict, change_note: str = "") -> dict:
    run = store.load(run_id)
    if run.get("final"):
        return {"ok": False, "error": "run already finalised; start a new run for a new design"}
    if not (run.get("intake_check") or {}).get("complete"):
        return {"ok": False, "error": "intake incomplete - ask the user the open questions and call submit_intake again before testing designs", "questions": (run.get("intake_check") or {}).get("questions")}
    used = len(run["rounds"])
    if used >= config.MAX_ROUNDS:
        return {"ok": False, "error": f"maximum {config.MAX_ROUNDS} rounds reached - call finalize_flange_run (status will be NEEDS_HUMAN)"}
    result = checks.run_all(spec, run["intake"])
    prev = run["rounds"][-1]["spec"] if run["rounds"] else None
    entry = {
        "round": used + 1,
        "at": now_iso(),
        "change_note": change_note,
        "spec": result["spec"],
        "changes": diff(prev, result["spec"]) if prev else [],
        "all_passed": result["all_passed"],
        "summary": result.get("summary", {}),
        "feedback": compact_feedback(result),
        "warnings": [{k: f.get(k) for k in ("test", "measured", "limit", "fix_hint")} for f in result.get("warnings", [])],
        "requires_human": result["requires_human"],
        "structural_errors": result["structural_errors"],
        "results": result["results"],
    }
    store.update(run_id, lambda r: r["rounds"].append(entry))
    rounds_left = config.MAX_ROUNDS - entry["round"]
    if result["all_passed"] and not result["requires_human"]:
        next_step = "All checks pass. Call finalize_flange_run with your assumptions and a one-paragraph summary."
    elif result["all_passed"]:
        next_step = "Checks pass but items need a human (see requires_human). Finalize; status will be NEEDS_HUMAN."
    elif rounds_left == 0:
        next_step = "Last round used and still failing. Call finalize_flange_run; status will be NEEDS_HUMAN."
    else:
        next_step = f"Revise the spec using every fix_hint (change only what is needed), then call submit_design_round again. {rounds_left} round(s) left."
    return {
        "ok": True,
        "round": entry["round"],
        "rounds_left": rounds_left,
        "all_passed": result["all_passed"],
        "summary": entry["summary"],
        "feedback": entry["feedback"],
        "warnings": entry["warnings"],
        "requires_human": entry["requires_human"],
        "structural_errors": entry["structural_errors"],
        "key_values": {r["test"]: {k: v for k, v in r["details"].items() if isinstance(v, (int, float, str))} for r in result["results"]},
        "next_step": next_step,
    }


def finalize(run_id: str, assumptions: list[str] | None = None, summary: str = "") -> dict:
    run = store.load(run_id)
    final = report.build_final(run, assumptions or [], summary)
    folder = store.run_dir(run_id)
    (folder / "final.json").write_text(json.dumps(final, indent=2, ensure_ascii=False), encoding="utf-8")
    (folder / "report.html").write_text(report.render_html(final), encoding="utf-8")

    def _apply(r: dict) -> None:
        r["final"] = final
        r["status"] = final["status"]

    store.update(run_id, _apply)
    return {
        "status": final["status"],
        "status_reasons": final["status_reasons"],
        "final_json_path": str(folder / "final.json"),
        "report_html_path": str(folder / "report.html"),
        "markdown_summary": report.markdown_summary(final),
    }
