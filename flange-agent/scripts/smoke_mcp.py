"""End-to-end smoke test of the MCP server over stdio (as DSH launches it), plus the dashboard.

Plays the model's role with a scripted tool sequence. Run: python scripts/smoke_mcp.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

ROOT = Path(__file__).resolve().parent.parent


def data(result) -> dict:
    if getattr(result, "structured_content", None):
        sc = result.structured_content
        return sc.get("result", sc) if isinstance(sc, dict) and set(sc) == {"result"} else sc
    return json.loads(result.content[0].text)


async def main() -> None:
    runs = Path(tempfile.mkdtemp(prefix="flange-smoke-"))
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "flange_agent.server"],
        env={**os.environ, "FLANGE_RUNS_DIR": str(runs), "FLANGE_DASHBOARD_PORT": os.environ.get("FLANGE_DASHBOARD_PORT", "8799"), "PYTHONUTF8": "1"},
        cwd=str(ROOT),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            print("server:", init.server_info.name, "| instructions bytes:", len(init.instructions or ""))
            tools = (await session.list_tools()).tools
            print("tools:", len(tools), [t.name for t in tools])

            call = session.call_tool
            start = data(await call("start_flange_run", {"request_text": "Need 20 blind flanges DN100 PN16 for cooling water, P265GH."}))
            rid = start["run_id"]
            print("run:", rid, start["dashboard_url"], start["dashboard"])

            q = data(await call("submit_intake", {"run_id": rid, "fields": {"flange_type": "blind", "dn": 100, "pn": 16, "medium": "cooling water", "material_preference": "P265GH", "quantity": 20}}))
            print("clarify questions:", [x["field"] for x in q["questions"]])
            q = data(await call("submit_intake", {"run_id": rid, "fields": {**q["intake"], "design_pressure_bar": 16, "design_temperature_c": 60, "user_answers": {"design_temperature_c": "60 C cooling water"}}}))
            print("intake complete:", q["complete"])

            hits = data(await call("search_company_docs", {"query": "DN100 PN16 water blind P265GH", "run_id": rid, "top_k": 3}))
            print("company hits:", [h["source"] for h in hits["hits"]])
            mat = data(await call("lookup_material", {"grade": "P265GH", "design_temperature_c": 60, "run_id": rid}))
            print("P265GH S @60C:", mat["allowable_S_mpa"])
            std = data(await call("lookup_standard_dimensions", {"dn": 100, "pn": 16, "run_id": rid}))
            row, g = std["en1092_type05"], std["en1514_ibc_gasket"]
            print("EN row:", {k: row[k] for k in ("D", "K", "L", "n", "bolt", "C", "d1", "f1")})
            web = data(await call("web_research", {"query": "P265GH plate price per kg", "run_id": rid}))
            print("tavily ok:", web["ok"], (web.get("error") or "")[:60])

            tmpl = data(await call("get_spec_template", {}))["template"]
            spec = {**tmpl, "dn": 100, "pn": 16, "design_pressure_bar": 16, "design_temperature_c": 60, "medium": "cooling water", "material": "P265GH",
                    "outer_diameter_mm": row["D"], "thickness_mm": row["C"], "bolt_circle_mm": row["K"], "bolt_hole_count": row["n"],
                    "bolt_hole_diameter_mm": row["L"], "bolt_size": row["bolt"], "quantity": 20}
            spec["sealing_face"] = {**tmpl["sealing_face"], "raised_face_diameter_mm": row["d1"], "raised_face_height_mm": row["f1"]}
            spec["gasket"] = {**tmpl["gasket"], "inner_diameter_mm": g["d1"], "outer_diameter_mm": g["d2"]}

            r1 = data(await call("submit_design_round", {"run_id": rid, "spec": spec, "change_note": "v1 from EN 1092-1 table"}))
            print("round 1:", r1["all_passed"], [(f["test"], f["measured"], f["limit"]) for f in r1["feedback"]])
            spec["thickness_mm"] = 22
            r2 = data(await call("submit_design_round", {"run_id": rid, "spec": spec, "change_note": "thickness 20 -> 22 per plate_thickness fix_hint (25 mm stock)"}))
            print("round 2:", r2["all_passed"], r2["summary"])

            fin = data(await call("finalize_flange_run", {"run_id": rid, "assumptions": ["Gasket: 2 mm compressed fibre IBC"], "summary": "Standard DN100 PN16 blind, thickened to 22 mm for UG-34 seating case."}))
            print("final:", fin["status"], fin["report_html_path"])
            print(fin["markdown_summary"])

            port = os.environ.get("FLANGE_DASHBOARD_PORT", "8799")
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/runs/{rid}") as resp:
                body = json.loads(resp.read())
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/runs/{rid}/report.html") as resp:
                html = resp.read()
            print("dashboard api rounds:", len(body["rounds"]), "| report.html bytes:", len(html))


if __name__ == "__main__":
    asyncio.run(main())
