#!/usr/bin/env bash
# Runs every AtomLine + flange-agent check in one go and prints a summary.
# Usage: bash atomline/test_all.sh [--skip-flange] [--skip-live]
#   --skip-flange  skip flange-agent (venv install, Nebius, pytest, MCP smoke)
#   --skip-live    skip checks that call Tavily/Nebius over the network
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

SKIP_FLANGE=0
SKIP_LIVE=0
for arg in "$@"; do
  case "$arg" in
    --skip-flange) SKIP_FLANGE=1 ;;
    --skip-live) SKIP_LIVE=1 ;;
  esac
done

PORT="${ATOMLINE_TEST_PORT:-8766}"
BRIDGE="atomline/webots/controllers/atomline_ipr_controller/atomline_ipr_controller.py"
LOGDIR="$(mktemp -d -t atomline-test)"
RESULTS=()
BRIDGE_PID=""
PASSPORT_BACKUP="$LOGDIR/passport.json.bak"

cleanup() {
  [ -n "$BRIDGE_PID" ] && kill "$BRIDGE_PID" 2>/dev/null
  # The research/pipeline steps rewrite passport.json; put the original back.
  [ -f "$PASSPORT_BACKUP" ] && cp "$PASSPORT_BACKUP" atomline/passport.json
  # The learn step appends to the knowledge base; restore or remove it.
  if [ -f "$LOGDIR/no_kb" ]; then rm -f atomline/knowledge_base.json; elif [ -f "$LOGDIR/knowledge_base.json.bak" ]; then cp "$LOGDIR/knowledge_base.json.bak" atomline/knowledge_base.json; fi
}
trap cleanup EXIT
[ -f atomline/passport.json ] && cp atomline/passport.json "$PASSPORT_BACKUP"
KB="atomline/knowledge_base.json"
KB_BACKUP="$LOGDIR/knowledge_base.json.bak"
if [ -f "$KB" ]; then cp "$KB" "$KB_BACKUP"; else touch "$LOGDIR/no_kb"; fi

run() { # run <name> <command...>
  local name="$1"; shift
  local log="$LOGDIR/$(echo "$name" | tr -c 'A-Za-z0-9' '_').log"
  printf '\n\033[1m▶ %s\033[0m\n' "$name"
  if "$@" >"$log" 2>&1; then
    RESULTS+=("PASS  $name")
    tail -n 3 "$log" | sed 's/^/    /'
  else
    RESULTS+=("FAIL  $name   (log: $log)")
    tail -n 15 "$log" | sed 's/^/    /'
  fi
}

skip() { RESULTS+=("SKIP  $1"); printf '\n\033[1m▶ %s\033[0m  (skipped)\n' "$1"; }

# --- 1. Static checks -------------------------------------------------------
run "AtomLine python compiles" python3 -m py_compile \
  atomline/research.py atomline/pipeline.py atomline/pipe_engineering.py atomline/demo_run.py "$BRIDGE"
run "ISO pipe calculator" python3 atomline/pipe_engineering.py --od 110 --pressure 16 --life 50 --cost-reduction 10

# --- 2. Tavily research -----------------------------------------------------
if [ "$SKIP_LIVE" = 1 ]; then
  skip "Tavily research (Stage 1)"
else
  run "Tavily research (Stage 1)" python3 -c "
import json, sys
sys.path.insert(0, 'atomline')
from pipeline import default_passport, run_research_stage
p = run_research_stage(default_passport(), save=False)
r = p['stages']['research']
assert r['status'] == 'done', r['data'].get('errors')
assert r['data']['citations'], 'no citations returned'
print('citations:', len(r['data']['citations']))
"
fi

# --- 3. AtomLine bridge: HTTP API, pipeline stages, demo -------------------
python3 "$BRIDGE" --standalone --port "$PORT" >"$LOGDIR/bridge.log" 2>&1 &
BRIDGE_PID=$!
for _ in $(seq 1 30); do
  curl -sf "http://127.0.0.1:$PORT/telemetry" >/dev/null 2>&1 && break
  sleep 0.3
done

run "Bridge /telemetry" curl -sf "http://127.0.0.1:$PORT/telemetry"
run "Bridge /shift-report" curl -sf "http://127.0.0.1:$PORT/shift-report"
run "Bridge dashboard HTML" curl -sf "http://127.0.0.1:$PORT/"

if [ "$SKIP_LIVE" = 1 ]; then
  skip "Bridge POST /pipeline/research"
else
  run "Bridge POST /pipeline/research" bash -c \
    "curl -sf -X POST http://127.0.0.1:$PORT/pipeline/research -H 'Content-Type: application/json' -d '{\"source\":\"test\"}' | python3 -c \"import json,sys; d=json.load(sys.stdin); s=d['stages']['research']; assert s['status']=='done', s; print('research status:', s['status'])\""
fi

run "Pipeline Gate1 → Plan → Trial → Gate2 → Learn" python3 - "$PORT" <<'PY'
import json, sys, urllib.request
base = f"http://127.0.0.1:{sys.argv[1]}"
def call(path, body=None):
    data = json.dumps(body if body is not None else {}).encode()
    req = urllib.request.Request(base + path, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=10) as r:
        out = json.loads(r.read())
    assert "error" not in out, f"{path}: {out['error']}"
    return out
for path in ("/passport/reset", "/pipeline/gate1-approve", "/pipeline/plan", "/pipeline/trial", "/pipeline/gate2-approve", "/pipeline/learn"):
    call(path)
    print("ok", path)
with urllib.request.urlopen(base + "/passport", timeout=10) as r:
    stages = json.loads(r.read())["stages"]
bad = [k for k in ("design_check", "process_planner", "trial", "production", "learning") if stages[k]["status"] not in ("done", "approved", "running")]
assert not bad, bad
print("stages OK")
PY
run "demo_run.py (drift, scrap reject, changeover)" python3 atomline/demo_run.py --base-url "http://127.0.0.1:$PORT"

kill "$BRIDGE_PID" 2>/dev/null; BRIDGE_PID=""

# --- 4. flange-agent --------------------------------------------------------
if [ "$SKIP_FLANGE" = 1 ]; then
  skip "flange-agent (all)"
else
  FA="$ROOT/flange-agent"
  VENV="$FA/.venv"
  if [ ! -x "$VENV/bin/python" ]; then
    run "flange-agent: create venv + install" bash -c \
      "python3 -m venv '$VENV' && '$VENV/bin/pip' install -q -e '$FA[dev]'"
  fi
  if [ -x "$VENV/bin/python" ]; then
    run "flange-agent: pytest" bash -c "cd '$FA' && '$VENV/bin/python' -m pytest -q tests"
    if [ "$SKIP_LIVE" = 1 ]; then
      skip "flange-agent: Nebius model list"
    else
      run "flange-agent: Nebius model list" bash -c "cd '$FA' && '$VENV/bin/python' scripts/list_models.py"
    fi
    run "flange-agent: MCP smoke (incl. Tavily web_research)" bash -c "cd '$FA' && '$VENV/bin/python' scripts/smoke_mcp.py"
  else
    RESULTS+=("FAIL  flange-agent venv could not be created")
  fi
fi

# --- Summary ----------------------------------------------------------------
printf '\n\033[1m===== SUMMARY =====\033[0m\n'
FAILS=0
for r in "${RESULTS[@]}"; do
  echo "$r"
  [[ "$r" == FAIL* ]] && FAILS=$((FAILS + 1))
done
echo "Logs: $LOGDIR"
[ "$FAILS" -eq 0 ] && echo "All checks passed." || echo "$FAILS check(s) failed."
exit "$FAILS"
