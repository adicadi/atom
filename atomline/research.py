#!/usr/bin/env python3
"""Tavily web research client for AtomLine Stage 1 (Research) Material Passport.

Uses Python standard library HTTP + .env loading so it runs in any Python 3
environment without requiring a virtualenv.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

TAVILY_SEARCH_URL = "https://api.tavily.com/search"
ATOMLINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ATOMLINE_DIR.parent


def _read_env_file_key(env_path: Path, key: str) -> str:
    if not env_path.is_file():
        return ""
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        if k.strip() == key:
            return v.strip().strip('"').strip("'")
    return ""


def get_tavily_api_key() -> str:
    """Resolve TAVILY_API_KEY from process environment or workspace .env files."""
    if os.environ.get("TAVILY_API_KEY"):
        return os.environ["TAVILY_API_KEY"].strip()
    for candidate in (REPO_ROOT / ".env", ATOMLINE_DIR / ".env", REPO_ROOT / "flange-agent" / ".env"):
        val = _read_env_file_key(candidate, "TAVILY_API_KEY")
        if val:
            return val
    return ""


def tavily_search(
    query: str,
    *,
    depth: str = "advanced",
    max_results: int = 5,
    include_domains: list[str] | None = None,
    timeout_s: float = 30.0,
) -> dict[str, Any]:
    """Execute a Tavily search query and return normalized results."""
    api_key = get_tavily_api_key()
    if not api_key:
        return {
            "ok": False,
            "engine": "tavily",
            "query": query,
            "error": "TAVILY_API_KEY is not set in environment or .env",
            "answer": None,
            "results": [],
            "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }

    payload: dict[str, Any] = {
        "query": query,
        "search_depth": "advanced" if depth == "advanced" else "basic",
        "max_results": max(1, min(int(max_results), 10)),
        "include_answer": True,
    }
    if include_domains:
        payload["include_domains"] = include_domains

    req = urllib.request.Request(
        TAVILY_SEARCH_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    retrieved_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:300]
        return {
            "ok": False,
            "engine": "tavily",
            "query": query,
            "error": f"Tavily HTTP {exc.code}: {body}",
            "answer": None,
            "results": [],
            "retrieved_at": retrieved_at,
        }
    except Exception as exc:
        return {
            "ok": False,
            "engine": "tavily",
            "query": query,
            "error": f"Tavily request failed: {type(exc).__name__}: {exc}",
            "answer": None,
            "results": [],
            "retrieved_at": retrieved_at,
        }

    results = [
        {
            "title": str(r.get("title") or ""),
            "url": str(r.get("url") or ""),
            "snippet": str(r.get("content") or "")[:600],
            "score": round(float(r["score"]), 4) if r.get("score") is not None else None,
        }
        for r in raw.get("results", [])
        if r.get("url")
    ]
    return {
        "ok": True,
        "engine": "tavily",
        "query": query,
        "answer": raw.get("answer"),
        "results": results,
        "retrieved_at": retrieved_at,
    }


def run_pipe_research(
    *,
    outer_diameter_mm: float,
    pressure_bar: float,
    sdr: float,
    material_grade: str,
    custom_query: str | None = None,
    depth: str = "advanced",
    max_results: int = 5,
) -> dict[str, Any]:
    """Run Tavily research for an HDPE pipe order (standards, tolerances, and qualification tests)."""
    sdr_label = str(int(sdr)) if float(sdr).is_integer() else str(sdr)
    od_label = str(int(outer_diameter_mm)) if float(outer_diameter_mm).is_integer() else str(outer_diameter_mm)
    pn_label = str(int(pressure_bar)) if float(pressure_bar).is_integer() else str(pressure_bar)

    queries = (
        [custom_query]
        if custom_query
        else [
            f"ISO 4427 PE100 HDPE pipe DN{od_label} SDR{sdr_label} PN{pn_label} wall thickness tolerance ISO 4065",
            f"ISO 4427 ISO 1167 hydrostatic pressure test MFR carbon black dispersion {material_grade} pipe extrusion",
        ]
    )

    all_sources: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    summaries: list[str] = []
    errors: list[str] = []
    retrieved_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    for q in queries:
        res = tavily_search(q, depth=depth, max_results=max_results)
        retrieved_at = res["retrieved_at"]
        if not res["ok"]:
            errors.append(str(res.get("error") or "unknown error"))
            continue
        if res.get("answer"):
            summaries.append(str(res["answer"]).strip())
        for item in res["results"]:
            url = item["url"]
            if url not in seen_urls:
                seen_urls.add(url)
                all_sources.append({**item, "query": q})

    all_sources.sort(key=lambda s: float(s["score"]) if s.get("score") is not None else 0.0, reverse=True)
    top_sources = all_sources[: max(max_results, 6)]
    citations = [f"{s['title']} — {s['url']}" if s.get("title") else s["url"] for s in top_sources]

    return {
        "ok": len(top_sources) > 0,
        "engine": "tavily",
        "search_depth": depth,
        "retrieved_at": retrieved_at,
        "queries": queries,
        "summary": " ".join(summaries).strip() if summaries else None,
        "citations": citations,
        "sources": top_sources,
        "errors": errors,
    }


if __name__ == "__main__":
    out = run_pipe_research(outer_diameter_mm=110, pressure_bar=16, sdr=11, material_grade="PE100-Blend-15R")
    print(json.dumps(out, indent=2))
