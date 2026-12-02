"""File-backed run store shared by the MCP server, the dashboard and the benchmark.

Each run lives in RUNS_DIR/<run_id>/run.json. Writes are atomic (tmp + replace)
so the dashboard can poll safely while the MCP server writes.
"""
from __future__ import annotations

import json
import os
import secrets
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config
from .facts import now_iso

_LOCK = threading.Lock()

STATUS_IN_PROGRESS = "IN_PROGRESS"
STATUS_NEEDS_INPUT = "NEEDS_INPUT"
STATUS_READY = "READY_FOR_CAD"
STATUS_NEEDS_HUMAN = "NEEDS_HUMAN"


def runs_dir() -> Path:
    config.RUNS_DIR.mkdir(parents=True, exist_ok=True)
    return config.RUNS_DIR


def _run_path(run_id: str) -> Path:
    if not run_id or any(c in run_id for c in "/\\.") or len(run_id) > 64:
        raise ValueError(f"invalid run_id: {run_id!r}")
    return runs_dir() / run_id / "run.json"


def new_run(request_text: str, source: str = "dsh") -> dict:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    run_id = f"FL-{stamp}-{secrets.token_hex(2)}"
    run = {
        "run_id": run_id,
        "created_at": now_iso(),
        "updated_at": now_iso(),
        "source": source,
        "request": request_text,
        "intake": {},
        "intake_check": None,
        "facts": [],
        "company_hits": [],
        "research_log": [],
        "rounds": [],
        "status": STATUS_IN_PROGRESS,
        "final": None,
    }
    save(run)
    return run


def load(run_id: str) -> dict:
    path = _run_path(run_id)
    if not path.exists():
        raise KeyError(f"unknown run_id {run_id!r}; call start_flange_run first")
    return json.loads(path.read_text(encoding="utf-8"))


def save(run: dict) -> None:
    run["updated_at"] = now_iso()
    path = _run_path(run["run_id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        tmp = path.with_suffix(f".tmp{os.getpid()}")
        tmp.write_text(json.dumps(run, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)


def update(run_id: str, fn) -> dict:
    run = load(run_id)
    fn(run)
    save(run)
    return run


def add_facts(run_id: str, facts: list[dict]) -> None:
    if not facts:
        return

    def _add(run: dict) -> None:
        seen = {(f["name"], json.dumps(f["value"], sort_keys=True), f["source_url"]) for f in run["facts"]}
        for fact in facts:
            key = (fact["name"], json.dumps(fact["value"], sort_keys=True), fact["source_url"])
            if key not in seen:
                run["facts"].append(fact)
                seen.add(key)

    update(run_id, _add)


def list_runs(limit: int = 50) -> list[dict[str, Any]]:
    out = []
    base = runs_dir()
    for path in sorted(base.glob("*/run.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]:
        try:
            run = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        out.append(
            {
                "run_id": run["run_id"],
                "created_at": run["created_at"],
                "updated_at": run["updated_at"],
                "status": run["status"],
                "rounds": len(run["rounds"]),
                "request": (run.get("request") or "")[:160],
                "source": run.get("source", "dsh"),
            }
        )
    return out


def run_dir(run_id: str) -> Path:
    return _run_path(run_id).parent
