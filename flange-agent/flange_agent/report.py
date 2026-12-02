"""Final output: spec JSON, test report, cost breakdown, sources, iteration log, status."""
from __future__ import annotations

import html
import json

from . import store
from .facts import LICENSED_STANDARD_FLAG, now_iso

DISCLAIMERS = [
    "Screening design: calculations follow ASME VIII-1 UG-34 / Appendix 2 style formulas with company safety factors. Final pressure-equipment verification (EN 13445-3 / EN 1591-1 / PED) must be signed off by a qualified engineer.",
    f"Standard dimensions come from public table transcriptions - {LICENSED_STANDARD_FLAG}.",
    "Company pack data (materials, prices, stock, rules) is fictional sample data for demonstration.",
]


def decide_status(run: dict) -> tuple[str, list[str]]:
    reasons: list[str] = []
    check = run.get("intake_check") or {}
    if not check.get("complete"):
        reasons.append("Intake incomplete: safety-critical inputs missing or unconfirmed.")
    if not run["rounds"]:
        reasons.append("No design round was tested.")
        return store.STATUS_NEEDS_HUMAN, reasons
    last = run["rounds"][-1]
    if not last["all_passed"]:
        reasons.append(f"Last tested design (round {last['round']}) still fails: {', '.join(f['test'] for f in last['feedback'])}.")
        if len(run["rounds"]) >= 5:
            reasons.append("Maximum of 5 design rounds reached.")
    if last.get("requires_human"):
        reasons += last["requires_human"]
    return (store.STATUS_READY if not reasons else store.STATUS_NEEDS_HUMAN), reasons


def _sources(run: dict) -> list[dict]:
    out: dict[str, dict] = {}
    for fact in run["facts"]:
        entry = out.setdefault(
            fact["source_url"],
            {"source": fact["source_url"], "used_for": [], "retrieved_at": fact["retrieved_at"], "confidence": fact["confidence"], "origin": fact.get("origin")},
        )
        entry["used_for"].append(fact["name"])
    if run["rounds"]:
        for res in run["rounds"][-1]["results"]:
            for src in res.get("sources", []):
                entry = out.setdefault(src, {"source": src, "used_for": [], "retrieved_at": None, "confidence": "high" if src.startswith("company_pack://") else "medium", "origin": "company" if src.startswith("company_pack://") else "table"})
                entry["used_for"].append(res["test"])
    for e in out.values():
        e["used_for"] = sorted(set(e["used_for"]))
    return sorted(out.values(), key=lambda e: (e["origin"] != "company", e["source"]))


def build_final(run: dict, assumptions: list[str], summary: str = "") -> dict:
    status, reasons = decide_status(run)
    last = run["rounds"][-1] if run["rounds"] else None
    cost = None
    if last:
        for res in last["results"]:
            if res["test"] == "cost":
                cost = res["details"].get("breakdown")
    intake_assumptions = (run.get("intake_check") or {}).get("assumptions", [])
    return {
        "run_id": run["run_id"],
        "status": status,
        "status_reasons": reasons,
        "generated_at": now_iso(),
        "summary": summary,
        "request": run["request"],
        "intake": run["intake"],
        "spec": last["spec"] if last else None,
        "test_report": [
            {
                "test": r["test"],
                "status": r["status"],
                "checks": [{k: i[k] for k in ("name", "measured", "limit", "unit", "comparison", "passed", "margin_pct", "severity")} for i in r["items"]],
                "key_values": {k: v for k, v in r["details"].items() if not isinstance(v, (dict, list))},
                "notes": r["notes"],
            }
            for r in (last["results"] if last else [])
        ],
        "cost_breakdown": cost,
        "sources": _sources(run),
        "facts": run["facts"],
        "iteration_log": [
            {
                "round": rd["round"],
                "at": rd["at"],
                "change_note": rd["change_note"],
                "changes": rd["changes"],
                "all_passed": rd["all_passed"],
                "failed": rd["feedback"],
                "summary": rd["summary"],
            }
            for rd in run["rounds"]
        ],
        "assumptions": intake_assumptions + list(assumptions or []),
        "disclaimers": DISCLAIMERS,
    }


# ------------------------------------------------------------------------- HTML

CSS = """
:root{--bg:#0f1115;--card:#171a21;--line:#2a2f3a;--fg:#e6e8ee;--mut:#9aa3b2;--ok:#3fb950;--bad:#f85149;--warn:#d29922;--acc:#76b900}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--fg)}
.wrap{max-width:1100px;margin:0 auto;padding:20px}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px 18px;margin:14px 0}
h1{font-size:20px;margin:0 0 4px}h2{font-size:15px;margin:0 0 10px;color:var(--mut);text-transform:uppercase;letter-spacing:.06em}
.badge{display:inline-block;padding:3px 10px;border-radius:999px;font-weight:700;font-size:12px}
.READY_FOR_CAD{background:rgba(63,185,80,.15);color:var(--ok);border:1px solid var(--ok)}
.NEEDS_HUMAN,.NEEDS_INPUT{background:rgba(210,153,34,.15);color:var(--warn);border:1px solid var(--warn)}
.IN_PROGRESS{background:rgba(118,185,0,.12);color:var(--acc);border:1px solid var(--acc)}
table{width:100%;border-collapse:collapse;font-size:13px}td,th{padding:5px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{color:var(--mut);font-weight:600}.pass{color:var(--ok)}.fail{color:var(--bad)}.warn{color:var(--warn)}.na{color:var(--mut)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px}
.kv{background:#11141a;border:1px solid var(--line);border-radius:10px;padding:8px 10px}.kv b{display:block;font-size:12px;color:var(--mut);font-weight:500}
.round{border-left:3px solid var(--line);padding:6px 12px;margin:8px 0}.round.ok{border-color:var(--ok)}.round.bad{border-color:var(--bad)}
code,pre{font-family:ui-monospace,Consolas,monospace;font-size:12px}pre{white-space:pre-wrap;background:#11141a;padding:10px;border-radius:10px;border:1px solid var(--line);max-height:420px;overflow:auto}
a{color:#58a6ff;word-break:break-all}.mut{color:var(--mut)}
"""


def _e(v) -> str:
    if isinstance(v, float):
        v = round(v, 2)
    return html.escape(str(v))


def render_html(final: dict) -> str:
    s = final.get("spec") or {}
    st = final["status"]
    parts = [f"<!doctype html><html><head><meta charset='utf-8'><title>{_e(final['run_id'])} – flange design</title><style>{CSS}</style></head><body><div class='wrap'>"]
    title = f"{s.get('flange_type', 'flange').title()} flange DN{s.get('dn', '?')} PN{s.get('pn', '?')} – {s.get('material', '?')}" if s else "Flange design"
    parts.append(f"<div class='card'><h1>{_e(title)}</h1><span class='badge {st}'>{st}</span> <span class='mut'>run {_e(final['run_id'])} · {_e(final['generated_at'])}</span>")
    if final.get("summary"):
        parts.append(f"<p>{_e(final['summary'])}</p>")
    if final["status_reasons"]:
        parts.append("<ul>" + "".join(f"<li class='warn'>{_e(r)}</li>" for r in final["status_reasons"]) + "</ul>")
    parts.append("</div>")

    if s:
        keys = [
            ("Outer diameter D", s.get("outer_diameter_mm"), "mm"),
            ("Thickness (overall)", s.get("thickness_mm"), "mm"),
            ("Bolt circle K", s.get("bolt_circle_mm"), "mm"),
            ("Holes", f"{s.get('bolt_hole_count')} × Ø{s.get('bolt_hole_diameter_mm')}", "mm"),
            ("Bolts", f"{s.get('bolt_size')} cl. {s.get('bolt_property_class')}", ""),
            ("Sealing face", f"{(s.get('sealing_face') or {}).get('form')} Ø{(s.get('sealing_face') or {}).get('raised_face_diameter_mm')} × {(s.get('sealing_face') or {}).get('raised_face_height_mm')} mm, Ra {(s.get('sealing_face') or {}).get('finish_ra_um')} µm", ""),
            ("Gasket", f"{(s.get('gasket') or {}).get('type')} {(s.get('gasket') or {}).get('inner_diameter_mm')}/{(s.get('gasket') or {}).get('outer_diameter_mm')}", "mm"),
            ("Material", s.get("material"), ""),
            ("Design P / T", f"{s.get('design_pressure_bar')} bar / {s.get('design_temperature_c')} °C", ""),
            ("Medium", s.get("medium"), ""),
            ("Corrosion allowance", s.get("corrosion_allowance_mm"), "mm"),
            ("Tolerances", json.dumps(s.get("tolerances")), ""),
            ("Finish", json.dumps(s.get("finish")), ""),
            ("Certificate", s.get("certificate"), ""),
            ("Quantity", s.get("quantity"), "pcs"),
        ]
        if s.get("adapter_pattern"):
            ap = s["adapter_pattern"]
            keys.append(("Adapter pattern", f"{ap.get('standard')}: {ap.get('bolt_hole_count')} × Ø{ap.get('bolt_hole_diameter_mm')} on K{ap.get('bolt_circle_mm')}, {ap.get('bolt_size')}, offset {ap.get('angular_offset_deg')}°", ""))
        parts.append("<div class='card'><h2>Design spec</h2><div class='grid'>" + "".join(f"<div class='kv'><b>{_e(k)}</b>{_e(v)} {_e(u)}</div>" for k, v, u in keys) + "</div></div>")

    parts.append("<div class='card'><h2>Test report</h2><table><tr><th>Test</th><th>Check</th><th>Value</th><th>Limit</th><th>Margin</th><th>Result</th></tr>")
    for t in final["test_report"]:
        cls = {"pass": "pass", "fail": "fail", "warn": "warn"}.get(t["status"], "na")
        first = True
        for c in t["checks"] or [{"name": "-", "measured": "", "limit": "", "unit": "", "passed": True, "margin_pct": None, "severity": "error", "comparison": ""}]:
            res = "PASS" if c["passed"] else ("WARN" if c["severity"] == "warning" else "FAIL")
            rc = "pass" if c["passed"] else ("warn" if c["severity"] == "warning" else "fail")
            margin = f"{c['margin_pct']:+.1f} %" if isinstance(c.get("margin_pct"), (int, float)) else ""
            limit = f"{c['comparison']} {c['limit']}" if c.get("comparison") else c["limit"]
            parts.append(
                f"<tr><td class='{cls}'>{_e(t['test']) if first else ''}</td><td>{_e(c['name'])}</td><td>{_e(c['measured'])} {_e(c['unit'])}</td>"
                f"<td>{_e(limit)}</td><td>{margin}</td><td class='{rc}'>{res}</td></tr>"
            )
            first = False
    parts.append("</table></div>")

    cost = final.get("cost_breakdown")
    if cost:
        parts.append("<div class='card'><h2>Cost breakdown (EUR)</h2><table>")
        parts.append(f"<tr><td>Finished mass</td><td>{cost['finished_mass_kg']:.2f} kg</td></tr>")
        parts.append(f"<tr><td>Material ({cost['material_price_eur_per_kg']:.2f} €/kg)</td><td>{cost['material_cost_per_piece']:.2f}</td></tr>")
        for op in cost["machining_operations"]:
            parts.append(f"<tr><td class='mut'>&nbsp;&nbsp;{_e(op['op'])} – {_e(op['machine'])} ({op['minutes']:.1f} min @ {op['rate']} €/h)</td><td>{op['cost_eur']:.2f}</td></tr>")
        parts.append(f"<tr><td>Machining total</td><td>{cost['machining_cost_per_piece']:.2f}</td></tr>")
        parts.append(f"<tr><td>Certificate {_e(cost['certificate'])} (per piece)</td><td>{cost['certificate_cost_per_piece']:.2f}</td></tr>")
        parts.append(f"<tr><th>Unit cost</th><th>{cost['unit_cost']:.2f}</th></tr><tr><th>Order cost × {cost['quantity']}</th><th>{cost['order_cost']:.2f}</th></tr>")
        parts.append(f"<tr><td>Quote incl. {cost['sales_margin'] * 100:.0f} % margin (unit / order)</td><td>{cost['unit_price_quote']:.2f} / {cost['order_price_quote']:.2f}</td></tr></table></div>")

    parts.append("<div class='card'><h2>Iteration log</h2>")
    for rd in final["iteration_log"]:
        ok = rd["all_passed"]
        parts.append(f"<div class='round {'ok' if ok else 'bad'}'><b>Round {rd['round']}</b> <span class='{'pass' if ok else 'fail'}'>{'all checks pass' if ok else str(len(rd['failed'])) + ' failing check(s)'}</span> <span class='mut'>{_e(rd['at'])}</span>")
        if rd.get("change_note"):
            parts.append(f"<div>Change: {_e(rd['change_note'])}</div>")
        if rd["changes"]:
            parts.append("<div class='mut'>" + "; ".join(f"{_e(c['field'])}: {_e(c['from'])} → {_e(c['to'])}" for c in rd["changes"][:20]) + "</div>")
        for f in rd["failed"]:
            parts.append(f"<div class='fail'>✗ {_e(f['test'])}: measured {_e(f['measured'])} vs limit {_e(f.get('comparison', ''))} {_e(f['limit'])} {_e(f.get('unit', ''))} — <span class='mut'>{_e(f['fix_hint'])}</span></div>")
        parts.append("</div>")
    parts.append("</div>")

    parts.append("<div class='card'><h2>Sources</h2><table><tr><th>Source</th><th>Used for</th><th>Retrieved</th><th>Confidence</th></tr>")
    for src in final["sources"]:
        link = f"<a href='{_e(src['source'])}'>{_e(src['source'])}</a>" if src["source"].startswith("http") else f"<code>{_e(src['source'])}</code>"
        parts.append(f"<tr><td>{link}</td><td>{_e(', '.join(src['used_for']))}</td><td>{_e(src['retrieved_at'] or '')}</td><td>{_e(src['confidence'])}</td></tr>")
    parts.append("</table></div>")

    parts.append("<div class='card'><h2>Assumptions &amp; disclaimers</h2><ul>" + "".join(f"<li>{_e(a)}</li>" for a in final["assumptions"]) + "</ul><ul class='mut'>" + "".join(f"<li>{_e(d)}</li>" for d in final["disclaimers"]) + "</ul></div>")
    parts.append("<div class='card'><h2>Spec JSON</h2><pre>" + _e(json.dumps(s, indent=2, ensure_ascii=False)) + "</pre></div>")
    parts.append("</div></body></html>")
    return "".join(parts)


def markdown_summary(final: dict) -> str:
    s = final.get("spec") or {}
    lines = [f"**Status: {final['status']}** (run `{final['run_id']}`)"]
    for r in final["status_reasons"]:
        lines.append(f"- {r}")
    if s:
        lines.append(
            f"\n**Spec:** {s.get('flange_type')} DN{s.get('dn')} PN{s.get('pn')}, {s.get('material')}, D={s.get('outer_diameter_mm')} mm, t={s.get('thickness_mm')} mm, "
            f"K={s.get('bolt_circle_mm')} mm, {s.get('bolt_hole_count')}×Ø{s.get('bolt_hole_diameter_mm')} ({s.get('bolt_size')} {s.get('bolt_property_class')}), qty {s.get('quantity')}"
        )
    lines.append("\n| Test | Status | Key check | Value | Limit | Margin |\n|---|---|---|---|---|---|")
    for t in final["test_report"]:
        numeric = [c for c in t["checks"] if c["comparison"] in (">=", "<=") and isinstance(c.get("margin_pct"), (int, float))]
        worst = next((c for c in t["checks"] if not c["passed"] and c["severity"] == "error"), None) or (min(numeric, key=lambda c: c["margin_pct"]) if numeric else (t["checks"][0] if t["checks"] else None))
        if worst:
            m = f"{worst['margin_pct']:+.1f}%" if isinstance(worst.get("margin_pct"), (int, float)) else ""
            lines.append(f"| {t['test']} | {t['status'].upper()} | {worst['name']} | {worst['measured']} {worst['unit']} | {worst['comparison']} {worst['limit']} | {m} |")
    c = final.get("cost_breakdown")
    if c:
        lines.append(f"\n**Cost:** {c['unit_cost']:.2f} €/pc (material {c['material_cost_per_piece']:.2f}, machining {c['machining_cost_per_piece']:.2f}, certificate {c['certificate_cost_per_piece']:.2f}); order {c['order_cost']:.2f} € for {c['quantity']} pcs")
    lines.append(f"\n**Rounds:** {len(final['iteration_log'])} · **Sources:** {len(final['sources'])} · **Assumptions:** {len(final['assumptions'])}")
    return "\n".join(lines)
