"""MCP server: Research & Design-Test Agent tools for custom pipe flanges.

Register in DSH/Atom as a stdio MCP server (see dsh/flange-agent.cordis.yml).
Tools appear to the model as mcp__flange__<tool>.
"""
from __future__ import annotations

import copy
from typing import Any

from mcp.server.mcpserver import MCPServer

from . import checks, company, config, dashboard, research, standards, store, workflow
from .intake import INTAKE_FIELDS
from .spec import ADAPTER_TEMPLATE, SPEC_TEMPLATE

INSTRUCTIONS = """\
You are the Research & Design-Test Agent for custom pipe flanges (blind / cover / adapter flanges)
at the (fictional) company in the company pack. Your job ends at a validated design spec with status
READY_FOR_CAD, or NEEDS_HUMAN. CAD handoff is out of scope.

HARD RULES
- Every number in the design comes from a tool: standard tables, company data, researched facts or the
  deterministic checks. Never invent dimensions, stresses, prices or factors from memory.
- Never guess safety-critical inputs (design pressure or PN, design temperature, DN, medium). If one is
  missing, ASK the user and wait.
- Prefer company data (search_company_docs, lookup_material) over web data. Cite every source.
- Standards are paywalled. Use the public tables and flag "verify against licensed standard".

WORKFLOW
1 INTAKE   start_flange_run(request_text). Extract the fields from the text, image or sketch
           (flange_type, dn, pn, design_pressure_bar, design_temperature_c, medium, material_preference,
           quantity, mating_standard, special_features{adapter_bolt_pattern, corrosion_allowance_mm, ...}).
           If you read values from an image, list them in image_extracted_fields; list anything inferred,
           cut off or blurred in uncertain_fields (it will be asked back). Then call submit_intake. When the
           user confirms an uncertain value, remove it from uncertain_fields.
           Give the user the dashboard_url once, as a link, so they can open it in the sidebar browser.
2 CLARIFY  If submit_intake returns questions, ask them all in one message and END YOUR TURN. When the user
           answers, call submit_intake again with the merged fields plus user_answers {field: "<user's words>"}
           for every answered question. Never fill an asked field yourself (not from steam tables, past designs
           or typical values); the tool rejects it. If no user can answer (headless run), finalize as NEEDS_HUMAN.
3 COMPANY  search_company_docs for similar past designs, material/stock/rules, supplier prices.
           lookup_material(grade, T) for every candidate grade.
4 RESEARCH lookup_standard_dimensions(dn, pn) for the EN 1092-1 Type 05 row, the EN 1514-1 gasket,
           ISO 273 holes, ISO 898-1 bolts and gasket factors. Use web_research (Tavily) for anything
           missing, e.g. supplier prices or a public table for the adapter standard, and fetch_source(url) to read
           a page before citing it. Use deep_research
           (Feynman) only for deeper technical questions. Store each value you rely on with record_fact
           (value, unit, source_url).
5 DRAFT    get_spec_template, then fill in design spec v1 from the tool data. For a standard blind flange,
           start from the table row and choose the material allowed for the medium (company rules). Take the
           corrosion allowance from company rules unless the customer gives a larger one.
6 TEST     submit_design_round(run_id, spec, change_note) runs all six checks: standard_conformance,
           plate_thickness (UG-34), bolt_load, geometry_rules, material_check, cost. It also runs
           intake_consistency. The individual check_* tools are for exploring options and do not log a round.
7 LOOP     Every failure comes back as {test, measured, limit, fix_hint}. Revise only what the feedback
           requires and explain the fix in change_note. Never lower pressure, temperature or DN and never
           change the medium to make a test pass. Re-test. At most 5 rounds.
8 OUTPUT   finalize_flange_run(run_id, assumptions, summary). Then call the `present` tool with
           report_html_path and final_json_path so the user gets the final card. If the status is
           READY_FOR_CAD and the user wants a drawing, hand off to the flange-cad-drafter skill
           (it calls get_cad_handoff and draws in CADCraft)
           (if `present` refuses the path, link report_url instead). Reply with the
           markdown_summary, the reasons for the status, and any material or thickness change made against
           the customer's preference.
Status READY_FOR_CAD is set by the tools only when the intake is complete, every check passes and nothing
needs human review. Do not claim it yourself.
"""

mcp = MCPServer(name="flange", title="Flange Research & Design-Test Agent", instructions=INSTRUCTIONS, version="0.1.0")


def _spec_arg(spec: dict | None) -> dict:
    if not isinstance(spec, dict):
        raise ValueError("spec must be a JSON object; see get_spec_template")
    return spec


# ------------------------------------------------------------------ intake / run

@mcp.tool()
def start_flange_run(request_text: str, input_source: str = "text") -> dict:
    """Start a new flange design run. Call once per customer request. Returns run_id and the live dashboard URL."""
    run = store.new_run(request_text)
    state = dashboard.start_background()
    return {
        "run_id": run["run_id"],
        "dashboard_url": dashboard.url(run["run_id"]),
        "dashboard": state,
        "input_source": input_source,
        "intake_fields": INTAKE_FIELDS,
        "next_step": "Extract the intake fields and call submit_intake(run_id, fields).",
    }


@mcp.tool()
def submit_intake(run_id: str, fields: dict) -> dict:
    """Validate the extracted intake. Returns the questions to ask the user if safety-critical inputs
    (pressure/PN, temperature, DN, medium) are missing. Call again after the user answers, adding
    user_answers {field: "<the user's own words>"} for each answered question; asked fields without a user
    answer are rejected."""
    result = workflow.set_intake(run_id, fields)
    result["next_step"] = (
        "Ask the user these questions in one message and wait for the answers." if result["questions"] else "Intake complete. Search company docs and look up standard dimensions."
    )
    return result


@mcp.tool()
def get_run_status(run_id: str) -> dict:
    """Current run state: intake, facts, rounds (failed checks per round) and status."""
    run = store.load(run_id)
    return {
        "run_id": run_id,
        "status": run["status"],
        "intake": run["intake"],
        "intake_check": run["intake_check"],
        "facts": len(run["facts"]),
        "rounds": [{"round": r["round"], "all_passed": r["all_passed"], "summary": r["summary"], "feedback": r["feedback"]} for r in run["rounds"]],
        "dashboard_url": dashboard.url(run_id),
        "final": bool(run["final"]),
    }


# ------------------------------------------------------------------ company docs

@mcp.tool()
def search_company_docs(query: str, kinds: list[str] | None = None, run_id: str | None = None, top_k: int = 8) -> dict:
    """Keyword search of the company pack: past designs (JSON + PDF), materials (price/kg), plate stock,
    machines, internal rules and supplier prices. kinds can filter to: past_design, materials, plate_stock,
    machines, suppliers, rule. Company data is preferred over web data."""
    hits = company.search(query, kinds, top_k)
    if run_id:
        store.update(run_id, lambda r: r["company_hits"].extend({"query": query, "source": h["source"], "kind": h["kind"]} for h in hits))
    return {"query": query, "hits": hits, "count": len(hits)}


@mcp.tool()
def lookup_material(grade: str, design_temperature_c: float, run_id: str | None = None) -> dict:
    """Company material data for a grade: yield at temperature, allowable stress S (yield / company safety
    factor), density, price/kg, temperature limits, certificate availability and plate stock."""
    mat = company.get_material(grade)
    if not mat:
        return {"found": False, "available_grades": [m["grade"] for m in company.materials()]}
    y, basis = company.yield_at(mat, float(design_temperature_c))
    sf = company.rules()["safety"]["plate_yield_safety_factor"]
    src = company.uri("materials.csv", f"grade={mat['grade']}")
    stock = [r for r in company.plate_stock() if company.normalize_grade(r["grade"]) == company.normalize_grade(mat["grade"])]
    out = {
        "found": True,
        "material": mat,
        "yield_at_T_mpa": y,
        "yield_basis": basis,
        "safety_factor": sf,
        "allowable_S_mpa": round(y / sf, 1) if y else None,
        "plate_stock": stock,
        "restrictions": (company.rules().get("material_restrictions") or {}).get(mat["grade"]),
        "source": src,
    }
    if run_id and y:
        from .facts import make_fact

        store.add_facts(
            run_id,
            [
                make_fact(f"{mat['grade']} Rp0.2 at {design_temperature_c} °C", y, "MPa", src, "high", origin="company", note=basis),
                make_fact(f"{mat['grade']} price", mat["price_eur_per_kg"], "EUR/kg", src, "high", origin="company"),
            ],
        )
    return out


# ------------------------------------------------------------------ research

@mcp.tool()
def lookup_standard_dimensions(dn: int, pn: int, bolt_size: str | None = None, run_id: str | None = None) -> dict:
    """Curated public-table data with citations: EN 1092-1 Type 05 row (D, K, L, n, bolt, C, d1, f1),
    EN 1514-1 IBC gasket, ISO 273 clearance holes, ISO 898-1 bolt stress area, ASME gasket factors.
    Values are flagged 'verify against licensed standard'."""
    out = standards.lookup(int(dn), int(pn), bolt_size)
    if run_id and out.get("facts"):
        store.add_facts(run_id, out["facts"])
    return out


@mcp.tool()
def web_research(query: str, run_id: str, depth: str = "basic", include_domains: list[str] | None = None) -> dict:
    """Tavily web search for standard dimensions (public tables), material data and supplier prices.
    depth: basic | advanced. Without TAVILY_API_KEY it falls back to Wikipedia search (snippets only).
    Then call record_fact for each value you use."""
    return research.tavily_search(query, run_id, depth=depth, include_domains=include_domains)


@mcp.tool()
def fetch_source(url: str, run_id: str, find: list[str] | None = None) -> dict:
    """Read one public web page (HTML/text) and log it for provenance, e.g. a public EN 1092-1 table or a
    supplier price page. `find` returns excerpts around those terms. Then record_fact(source_url=url)."""
    return research.fetch_source(url, run_id, find)


@mcp.tool()
def deep_research(question: str, run_id: str) -> dict:
    """Deeper technical research with the Feynman research agent CLI (multi-source, cited), e.g. gasket
    factors m/y for a gasket type, or temperature limits. Slow (minutes). Falls back to Tavily advanced."""
    return research.deep_research(question, run_id)


@mcp.tool()
def record_fact(run_id: str, name: str, value: Any, unit: str, source_url: str, confidence: str = "medium", note: str = "") -> dict:
    """Store a fact as {value, unit, source_url, retrieved_at, confidence}. source_url must be a URL that a
    research tool returned in this run, or a company_pack:// URI. If the value does not appear in the
    retrieved snippet, confidence is downgraded to low."""
    return research.record_fact(run_id, name, value, unit, source_url, confidence, note)


# ------------------------------------------------------------------ spec + tests

@mcp.tool()
def get_spec_template() -> dict:
    """JSON template and field conventions for the design spec, plus valid gasket types, bolt sizes and grades."""
    return {
        "template": copy.deepcopy(SPEC_TEMPLATE),
        "adapter_pattern_template": copy.deepcopy(ADAPTER_TEMPLATE),
        "conventions": {
            "thickness_mm": "OVERALL finished thickness including raised face; strength uses thickness minus raised_face_height_mm",
            "standard_basis": "'EN 1092-1 Type 05' for table-conforming flanges, 'custom' for non-standard covers",
            "corrosion_allowance_mm": "from company rules for medium/material family unless customer requires more",
            "units": "mm, bar(g), °C, EUR",
        },
        "gasket_types": standards.gasket_types(),
        "bolt_sizes": standards.bolt_sizes(),
        "bolt_property_classes": list(company.rules()["bolting"]["property_classes"]),
        "materials": [m["grade"] for m in company.materials()],
        "certificates": list(company.rules()["certificates"]["costs"]),
    }


def _single(name: str, spec: dict) -> dict:
    res = checks.run_all(_spec_arg(spec), only=[name])
    if res["structural_errors"]:
        return {"test": name, "passed": False, "structural_errors": res["structural_errors"], "feedback": res["feedback"]}
    return res["results"][0]


@mcp.tool()
def check_standard_conformance(spec: dict) -> dict:
    """a. Compare spec with the EN 1092-1 Type 05 table row (DN/PN); flags deviations. Does not log a round."""
    return _single("standard_conformance", spec)


@mcp.tool()
def check_plate_thickness(spec: dict) -> dict:
    """b. Flat cover thickness: t_req = d*sqrt(C*P/(S*E) + 1.9*W*hG/(S*E*d^3)) + CA, operating and gasket
    seating; S = yield(T) / company safety factor. Does not log a round."""
    return _single("plate_thickness", spec)


@mcp.tool()
def check_bolt_load(spec: dict) -> dict:
    """c. Pressure thrust + gasket load vs bolt count x stress area x allowable stress. Does not log a round."""
    return _single("bolt_load", spec)


@mcp.tool()
def check_geometry_rules(spec: dict) -> dict:
    """d. Hole-to-edge distance, ISO 273 clearance hole, min ligament between holes (incl. adapter pattern),
    raised face/gasket vs holes, stock plate thickness, machine envelope. Does not log a round."""
    return _single("geometry_rules", spec)


@mcp.tool()
def check_material(spec: dict) -> dict:
    """e. Grade allowed for medium/temperature, company restrictions, corrosion allowance, gasket suitability,
    in stock, EN 10204 3.1 certificate availability. Does not log a round."""
    return _single("material_check", spec)


@mcp.tool()
def estimate_cost(spec: dict) -> dict:
    """f. Cost: finished mass x price/kg + machining time x machine rate + certificate cost. Does not log a round."""
    return _single("cost", spec)


@mcp.tool()
def submit_design_round(run_id: str, spec: dict, change_note: str = "") -> dict:
    """Run ALL tests on a spec and log it as the next design round (max 5). Returns pass/fail per test,
    structured feedback [{test, measured, limit, fix_hint}] and the next step. change_note: what you changed and why."""
    return workflow.submit_round(run_id, _spec_arg(spec), change_note)


@mcp.tool()
def finalize_flange_run(run_id: str, assumptions: list[str] | None = None, summary: str = "") -> dict:
    """Write final spec JSON + HTML report card (spec, test report with margins, cost breakdown, sources,
    iteration log, assumptions). Status READY_FOR_CAD or NEEDS_HUMAN is decided by the tool. Afterwards call
    `present` with report_html_path and final_json_path."""
    out = workflow.finalize(run_id, assumptions or [], summary)
    out["dashboard_url"] = dashboard.url(run_id)
    out["report_url"] = f"http://{config.DASHBOARD_HOST}:{config.DASHBOARD_PORT}/runs/{run_id}/report.html"
    return out


@mcp.tool()
def get_cad_handoff(run_id: str) -> dict:
    """CAD hand-off for a finalized READY_FOR_CAD run: an explicit 2D drawing package (layers, every
    circle/line/polyline/hatch/dimension/text with exact coordinates in mm, title block, notes, verification
    counts, engineering basis for later simulation) plus a reference DXF and PNG preview. A drafting agent
    draws exactly these entities in CADCraft (cadcraft_* tools) and saves drawing_target_dxf. Never derive
    or change a dimension while drawing."""
    from . import cad

    try:
        out = cad.create_handoff(run_id)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    pkg = out.pop("package")
    return {"ok": True, **out, "verification": pkg["verification"], "layers": pkg["layers"], "entities": pkg["entities"], "title_block": pkg["title_block"], "notes": pkg["notes"], "frame": pkg["frame"]}


def main() -> None:
    dashboard.start_background()
    mcp.run("stdio")


if __name__ == "__main__":
    main()
