"""Live loop dashboard (stdlib HTTP server). Open in the DSH right-sidebar Browser tab.

GET /                      single-page dashboard (?run=<id> to pin a run)
GET /api/runs              run list
GET /api/runs/<id>         full run JSON
GET /runs/<id>/report.html final report card
"""
from __future__ import annotations

import json
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from . import config, store

PAGE = r"""<!doctype html><html><head><meta charset="utf-8"><title>Flange Design-Test Loop</title>
<style>
:root{--bg:#0f1115;--card:#171a21;--line:#2a2f3a;--fg:#e6e8ee;--mut:#9aa3b2;--ok:#3fb950;--bad:#f85149;--warn:#d29922;--acc:#76b900}
*{box-sizing:border-box}body{margin:0;font:13px/1.45 system-ui,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--fg)}
header{display:flex;gap:10px;align-items:center;padding:10px 14px;border-bottom:1px solid var(--line)}header b{color:var(--acc)}
select{background:var(--card);color:var(--fg);border:1px solid var(--line);border-radius:8px;padding:4px 6px;max-width:60%}
main{padding:10px 14px}.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px;margin:10px 0}
h2{font-size:12px;margin:0 0 8px;color:var(--mut);text-transform:uppercase;letter-spacing:.06em}
.badge{display:inline-block;padding:2px 9px;border-radius:999px;font-weight:700;font-size:11px;border:1px solid}
.READY_FOR_CAD{color:var(--ok)}.NEEDS_HUMAN,.NEEDS_INPUT{color:var(--warn)}.IN_PROGRESS{color:var(--acc)}
.round{border-left:3px solid var(--line);padding:6px 10px;margin:8px 0}.round.ok{border-color:var(--ok)}.round.bad{border-color:var(--bad)}
.pass{color:var(--ok)}.fail{color:var(--bad)}.warn{color:var(--warn)}.mut{color:var(--mut)}
.chips span{display:inline-block;margin:2px 4px 2px 0;padding:1px 8px;border-radius:999px;border:1px solid var(--line);font-size:11px}
.fb{margin:3px 0 3px 4px}.fix{color:var(--mut)}table{width:100%;border-collapse:collapse}td{padding:3px 6px;border-bottom:1px solid var(--line)}
a{color:#58a6ff}code{font-family:ui-monospace,Consolas,monospace;font-size:12px}
</style></head><body>
<header><b>◆ Flange Research &amp; Design-Test Agent</b><select id="sel"></select><span id="st"></span><a id="rep" target="_blank"></a></header>
<main id="main"><p class="mut">Waiting for runs… start one in DSH chat.</p></main>
<script>
const qs=new URLSearchParams(location.search);let pinned=qs.get('run');let last='';
const e=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num=v=>typeof v==='number'?Math.round(v*100)/100:v;
async function tick(){
  try{
    const runs=await (await fetch('/api/runs')).json();
    const sel=document.getElementById('sel');
    sel.innerHTML=runs.map(r=>`<option value="${e(r.run_id)}">${e(r.run_id)} · ${e(r.status)} · ${r.rounds} rnd · ${e(r.request.slice(0,50))}</option>`).join('');
    const id=pinned||(runs[0]&&runs[0].run_id); if(!id)return; sel.value=id;
    const run=await (await fetch('/api/runs/'+encodeURIComponent(id))).json();
    const sig=run.updated_at+run.status; if(sig===last)return; last=sig; render(run);
  }catch(err){console.error(err)}
}
function render(run){
  document.getElementById('st').innerHTML=`<span class="badge ${run.status}">${run.status}</span>`;
  const rep=document.getElementById('rep'); if(run.final){rep.href='/runs/'+run.run_id+'/report.html';rep.textContent='final card ↗'}else{rep.textContent=''}
  let h=`<div class="card"><h2>Request</h2>${e(run.request)}`;
  const ic=run.intake_check; if(ic){
    h+=`<div class="chips" style="margin-top:6px">${Object.entries(run.intake||{}).filter(([k,v])=>v!==null&&v!==''&&typeof v!=='object').map(([k,v])=>`<span>${e(k)}: ${e(v)}</span>`).join('')}</div>`;
    if(ic.questions&&ic.questions.length)h+=`<div class="warn">Clarification needed:<ul>${ic.questions.map(q=>`<li>${e(q.question)}</li>`).join('')}</ul></div>`;
  }
  h+=`</div>`;
  const facts=run.facts||[]; const comp=(run.company_hits||[]).length; const res=(run.research_log||[]);
  h+=`<div class="card"><h2>Research</h2><span class="mut">${facts.length} facts · ${comp} company-doc hits · ${res.length} web/deep searches</span>`;
  if(facts.length)h+=`<table>${facts.slice(-12).map(f=>`<tr><td>${e(f.name)}</td><td>${e(JSON.stringify(f.value))} ${e(f.unit)}</td><td class="mut">${e(f.confidence)}</td><td class="mut" style="word-break:break-all">${e(f.source_url)}</td></tr>`).join('')}</table>`;
  h+=`</div><div class="card"><h2>Design-test loop (${run.rounds.length}/5)</h2>`;
  if(!run.rounds.length)h+=`<span class="mut">No design submitted yet.</span>`;
  for(const rd of run.rounds){
    h+=`<div class="round ${rd.all_passed?'ok':'bad'}"><b>Round ${rd.round}</b> <span class="${rd.all_passed?'pass':'fail'}">${rd.all_passed?'✓ all checks pass':'✗ '+rd.feedback.length+' failing'}</span> <span class="mut">${e(rd.at)}</span>`;
    h+=`<div class="chips">${Object.entries(rd.summary||{}).map(([k,v])=>`<span class="${v==='pass'?'pass':v==='fail'?'fail':v==='warn'?'warn':'mut'}">${e(k)}: ${e(v)}</span>`).join('')}</div>`;
    if(rd.change_note)h+=`<div>Fix applied: ${e(rd.change_note)}</div>`;
    if(rd.changes&&rd.changes.length)h+=`<div class="mut">${rd.changes.slice(0,12).map(c=>`${e(c.field)}: ${e(c.from)} → ${e(c.to)}`).join(' · ')}</div>`;
    for(const f of rd.feedback)h+=`<div class="fb fail">✗ ${e(f.test)} — measured <b>${e(num(f.measured))}</b> ${e(f.unit||'')} vs limit ${e(f.comparison||'')} <b>${e(Array.isArray(f.limit)?f.limit.join(', '):num(f.limit))}</b><div class="fix">↳ ${e(f.fix_hint)}</div></div>`;
    h+=`</div>`;
  }
  h+=`</div>`;
  if(run.final){const f=run.final; const c=f.cost_breakdown;
    h+=`<div class="card"><h2>Final</h2><span class="badge ${f.status}">${f.status}</span> ${f.status_reasons.map(r=>`<div class="warn">${e(r)}</div>`).join('')}`;
    if(c)h+=`<div style="margin-top:6px">Unit cost <b>${num(c.unit_cost)} €</b> · order ${num(c.order_cost)} € (${c.quantity} pcs) · mass ${num(c.finished_mass_kg)} kg</div>`;
    h+=`<div><a href="/runs/${e(run.run_id)}/report.html" target="_blank">Open full report card</a></div></div>`;
  }
  document.getElementById('main').innerHTML=h;
}
document.getElementById('sel').onchange=ev=>{pinned=ev.target.value;last='';tick()};
tick();setInterval(tick,2000);
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep stdio clean for MCP
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        path = urlparse(self.path).path
        try:
            if path == "/":
                return self._send(200, PAGE.encode(), "text/html; charset=utf-8")
            if path == "/api/whoami":
                return self._send(200, json.dumps({"service": SERVICE_ID, "runs_dir": str(config.RUNS_DIR)}).encode(), "application/json")
            if path == "/api/runs":
                return self._send(200, json.dumps(store.list_runs()).encode(), "application/json")
            if path.startswith("/api/runs/"):
                run = store.load(path.rsplit("/", 1)[1])
                return self._send(200, json.dumps(run, ensure_ascii=False).encode(), "application/json")
            if path.startswith("/runs/") and path.endswith("/report.html"):
                run_id = path.split("/")[2]
                report = store.run_dir(run_id) / "report.html"
                if report.exists():
                    return self._send(200, report.read_bytes(), "text/html; charset=utf-8")
            return self._send(404, b"not found", "text/plain")
        except (KeyError, ValueError) as exc:
            return self._send(404, str(exc).encode(), "text/plain")


_server: ThreadingHTTPServer | None = None


def url(run_id: str | None = None) -> str:
    base = f"http://{config.DASHBOARD_HOST}:{config.DASHBOARD_PORT}/"
    return base + (f"?run={run_id}" if run_id else "")


SERVICE_ID = "flange-agent-dashboard"
PORT_ATTEMPTS = 10


def _is_our_dashboard(port: int) -> bool:
    """True when `port` serves a flange dashboard over the same runs dir (safe to share)."""
    try:
        with urllib.request.urlopen(f"http://{config.DASHBOARD_HOST}:{port}/api/whoami", timeout=2) as resp:
            info = json.loads(resp.read())
    except (OSError, ValueError):
        return False
    return info.get("service") == SERVICE_ID and info.get("runs_dir") == str(config.RUNS_DIR)


def start_background() -> str:
    """Serve the dashboard from a daemon thread on the first usable port from DASHBOARD_PORT.

    A port held by another flange dashboard over the same runs dir is reused; a port held by
    anything else (e.g. another tool's dashboard) is skipped. config.DASHBOARD_PORT is updated
    so url() always points at a flange dashboard.
    """
    global _server
    if _server is not None:
        return "running"
    base = config.DASHBOARD_PORT
    for port in range(base, base + PORT_ATTEMPTS):
        try:
            _server = ThreadingHTTPServer((config.DASHBOARD_HOST, port), Handler)
        except OSError:
            if _is_our_dashboard(port):
                config.DASHBOARD_PORT = port
                return f"shared with another flange dashboard on port {port}"
            continue
        config.DASHBOARD_PORT = port
        threading.Thread(target=_server.serve_forever, daemon=True, name="flange-dashboard").start()
        return "running" if port == base else f"running on port {port} ({base} was taken by another service)"
    return f"unavailable: ports {base}-{base + PORT_ATTEMPTS - 1} are all taken by other services"


def main() -> None:
    srv = ThreadingHTTPServer((config.DASHBOARD_HOST, config.DASHBOARD_PORT), Handler)
    print(f"Dashboard on {url()} (runs dir: {config.RUNS_DIR})", file=sys.stderr)
    srv.serve_forever()


if __name__ == "__main__":
    main()
