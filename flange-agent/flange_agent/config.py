"""Paths and environment configuration."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(REPO_ROOT / ".env")


def _path(env: str, default: Path) -> Path:
    value = os.environ.get(env)
    return Path(value).expanduser().resolve() if value else default


COMPANY_PACK = _path("FLANGE_COMPANY_PACK", REPO_ROOT / "company_pack")
RUNS_DIR = _path("FLANGE_RUNS_DIR", Path.cwd() / "flange_runs")
DASHBOARD_HOST = "127.0.0.1"
DASHBOARD_PORT = int(os.environ.get("FLANGE_DASHBOARD_PORT", "8790"))
MAX_ROUNDS = 5


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)
