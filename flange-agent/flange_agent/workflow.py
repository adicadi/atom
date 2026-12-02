"""Run-level workflow shared by the MCP server and the benchmark runner."""
from __future__ import annotations

import json

from . import checks, config, intake, report, store
from .facts import now_iso
from .spec import diff


def set_intake(run_id: str, fields: dict) -> dict:
    """Validate and store the intake.

    A safety-critical field that an earlier call asked the user for may only be filled together with
    `user_answers[field]` (the user's own words). Otherwise the call is rejected: the model must end its
    turn and wait, never fill an asked field from its own assumption, a past design or a steam table.
    """
    run = store.load(run_id)
    fields = dict(fields or {})
    user_answers = {k: str(v).strip() for k, v in (fields.pop("user_answers", None) or {}).items() if str(v).strip()}
    asked = {q["field"] for q in ((run.get("intake_check") or {}).get("questions") or [])} & set(intake.SAFETY_CRITICAL_FIELDS)
    provenance = dict((run.get("intake") or {}).get("provenance") or {})
    unconfirmed = [f for f in sorted(asked) if fields.get(f) is not None and f not in user_answers]
    if unconfirmed:
        return {
            "intake": run.get("intake") or {},
            "complete": False,
            "rejected": True,
            "error": (
                f"{unconfirmed} were asked of the user and may only be filled with the user's answer: pass user_answers "
                "{field: \"<the user's own words>\"}. Do not assume them (not from steam tables, past designs or typical values). "
                "End your turn with the question and wait for the user; with no user available, finalize as NEEDS_HUMAN."
            ),
            "questions": (run.get("intake_check") or {}).get("questions") or [],
            "assumptions": [],
            "suggestions": {},
        }
    for f, quote in user_answers.items():
        provenance[f] = {"source": "user_answer", "quote": quote}
    result = intake.validate(fields)
    for f in intake.SAFETY_CRITICAL_FIELDS:
        if result["intake"].get(f) is not None and f not in provenance:
            provenance[f] = {"source": "request"}
    result["intake"]["provenance"] = provenance

    def _apply(r: dict) -> None:
        r["intake"] = result["intake"]
        r["intake_check"] = {k: result[k] for k in ("complete", "questions", "assumptions", "suggestions")}
        r["status"] = store.STATUS_IN_PROGRESS if result["complete"] else store.STATUS_NEEDS_INPUT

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
