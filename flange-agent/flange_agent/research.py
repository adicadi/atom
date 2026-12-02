"""Web research (Tavily) and deep research (Feynman CLI), with provenance logging.

Every search result is logged in the run so that facts recorded later can be
checked against a source that was actually retrieved.
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

import httpx

from . import config, store
from .facts import make_fact, now_iso

TAVILY_URL = "https://api.tavily.com/search"
URL_RE = re.compile(r"https?://[^\s\)\]\"'<>]+")


def _log(run_id: str | None, entry: dict) -> None:
    if not run_id:
        return
    store.update(run_id, lambda run: run["research_log"].append(entry))


USER_AGENT = "flange-agent/0.1 (engineering research tool; https://www.mediawiki.org/wiki/API:Etiquette)"
TAG_RE = re.compile(r"<(script|style|noscript)[^>]*>.*?</\1>|<[^>]+>", re.S | re.I)


def _html_to_text(html: str) -> str:
    import html as htmlmod

    text = TAG_RE.sub(" ", html)
    return re.sub(r"\s+", " ", htmlmod.unescape(text)).strip()


def wikipedia_search(query: str, run_id: str | None = None, max_results: int = 5) -> dict:
    """Keyless fallback: Wikipedia's official search API (titles + snippets)."""
    try:
        resp = httpx.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action": "query", "list": "search", "srsearch": query, "format": "json", "srlimit": max_results},
            headers={"User-Agent": USER_AGENT},
            timeout=30,
        )
        resp.raise_for_status()
        hits = resp.json().get("query", {}).get("search", [])
    except Exception as exc:
        result = {"ok": False, "engine": "wikipedia", "error": f"Wikipedia search failed: {type(exc).__name__}: {exc}", "query": query, "results": []}
        _log(run_id, {"tool": "wikipedia", "query": query, "at": now_iso(), "ok": False, "error": result["error"]})
        return result
    results = [
        {"title": h["title"], "url": "https://en.wikipedia.org/wiki/" + h["title"].replace(" ", "_"), "content": _html_to_text(h.get("snippet", "")), "score": None}
        for h in hits
    ]
    retrieved = now_iso()
    _log(run_id, {"tool": "wikipedia", "query": query, "at": retrieved, "ok": True, "results": results})
    return {
        "ok": True,
        "engine": "wikipedia (keyless fallback - TAVILY_API_KEY not set)",
        "query": query,
        "retrieved_at": retrieved,
        "results": results,
        "note": "Snippets only. Call fetch_source(url) to read a page before recording facts. For standard tables, fetch the known public table URLs from lookup_standard_dimensions sources.",
    }


def fetch_source(url: str, run_id: str | None = None, find: list[str] | None = None, max_chars: int = 4000) -> dict:
    """Download one public web page, log its text for provenance, return excerpts around `find` terms."""
    if not url.startswith(("http://", "https://")):
        return {"ok": False, "error": "url must be http(s)"}
    try:
        resp = httpx.get(url, headers={"User-Agent": USER_AGENT}, timeout=40, follow_redirects=True)
        resp.raise_for_status()
    except Exception as exc:
        error = f"fetch failed: {type(exc).__name__}: {exc}"
        _log(run_id, {"tool": "fetch", "query": url, "at": now_iso(), "ok": False, "error": error})
        return {"ok": False, "url": url, "error": error}
    ctype = resp.headers.get("content-type", "")
    if "html" in ctype or "text" in ctype or "json" in ctype:
        text = _html_to_text(resp.text) if "html" in ctype else resp.text
    else:
        return {"ok": False, "url": url, "error": f"unsupported content type {ctype!r} (PDF/binary not parsed)"}
    text = text[:60000]
    excerpts = []
    for term in find or []:
        for m in re.finditer(re.escape(term), text, re.I):
            excerpts.append({"term": term, "text": text[max(0, m.start() - 300) : m.end() + 300]})
            if len([e for e in excerpts if e["term"] == term]) >= 3:
                break
    retrieved = now_iso()
    _log(run_id, {"tool": "fetch", "query": url, "at": retrieved, "ok": True, "results": [{"url": url, "content": text}]})
    return {
        "ok": True,
        "url": url,
        "retrieved_at": retrieved,
        "chars": len(text),
        "excerpts": excerpts,
        "text": text[:max_chars] if not excerpts else "",
        "note": "Page text logged; record_fact(source_url=this url) will check the value against the full page.",
    }


def tavily_search(query: str, run_id: str | None = None, depth: str = "basic", max_results: int = 6, include_domains: list[str] | None = None) -> dict:
    key = config.env("TAVILY_API_KEY")
    if not key:
        return wikipedia_search(query, run_id, max_results=min(max_results, 8))
    payload = {
        "query": query,
        "search_depth": "advanced" if depth == "advanced" else "basic",
        "max_results": max(1, min(max_results, 10)),
        "include_answer": True,
    }
    if include_domains:
        payload["include_domains"] = include_domains
    try:
        resp = httpx.post(TAVILY_URL, json=payload, headers={"Authorization": f"Bearer {key}"}, timeout=45)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:  # network/API failure is reported, not hidden
        result = {"ok": False, "error": f"Tavily request failed: {type(exc).__name__}: {exc}", "query": query, "results": []}
        _log(run_id, {"tool": "tavily", "query": query, "at": now_iso(), "ok": False, "error": result["error"]})
        return result
    results = [
        {"title": r.get("title"), "url": r.get("url"), "content": (r.get("content") or "")[:1500], "score": r.get("score")}
        for r in data.get("results", [])
    ]
    retrieved = now_iso()
    _log(run_id, {"tool": "tavily", "query": query, "at": retrieved, "ok": True, "answer": data.get("answer"), "results": results})
    return {
        "ok": True,
        "query": query,
        "retrieved_at": retrieved,
        "answer": data.get("answer"),
        "results": results,
        "note": "Record any number you will use with record_fact(source_url=<one of these urls>). Standards are paywalled: public tables only, flag 'verify against licensed standard'.",
    }


def feynman_available() -> str | None:
    cmd = config.env("FEYNMAN_CMD", "feynman")
    found = shutil.which(cmd) or (cmd if Path(cmd).exists() else None)
    if not found and os.name == "nt":  # default Windows install location (PATH may not be refreshed yet)
        default = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "feynman" / "bin" / "feynman.cmd"
        found = str(default) if default.exists() else None
    return found


def deep_research(question: str, run_id: str | None = None) -> dict:
    """Run the Feynman CLI one-shot (`feynman --no-session -p "<question>"`).

    Feynman's stdout format is not documented, so we capture stdout and any files it
    writes under its working directory, and extract cited URLs. Falls back to
    Tavily advanced search when Feynman is not installed or fails.
    """
    exe = feynman_available()
    timeout = int(config.env("FEYNMAN_TIMEOUT_S", "600"))
    if exe:
        workdir = Path(tempfile.mkdtemp(prefix="feynman-"))
        extra = shlex.split(config.env("FEYNMAN_EXTRA_ARGS", ""), posix=False)
        args = [exe, "--no-session", "--cwd", str(workdir), *extra, "--prompt", question]
        env = {**os.environ, "FEYNMAN_TELEMETRY": "off", "DO_NOT_TRACK": "1"}
        try:
            proc = subprocess.run(args, cwd=workdir, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, env=env, stdin=subprocess.DEVNULL)
            files = {}
            for path in workdir.rglob("*"):
                if path.is_file() and path.suffix.lower() in (".md", ".txt", ".json") and path.stat().st_size < 400_000:
                    files[str(path.relative_to(workdir))] = path.read_text(encoding="utf-8", errors="replace")
            text = proc.stdout.strip() + "\n\n" + "\n\n".join(f"## {k}\n{v}" for k, v in files.items())
            if proc.returncode == 0 and text.strip():
                urls = sorted(set(u.rstrip(".,;") for u in URL_RE.findall(text)))
                retrieved = now_iso()
                answer = text.strip()[:12000]
                _log(run_id, {"tool": "feynman", "query": question, "at": retrieved, "ok": True, "answer": answer, "results": [{"url": u, "content": answer} for u in urls]})
                return {
                    "ok": True,
                    "engine": "feynman",
                    "question": question,
                    "retrieved_at": retrieved,
                    "answer": answer,
                    "cited_urls": urls,
                    "output_files": list(files),
                    "usable_for_facts": bool(urls),
                    "note": (
                        "Record values with record_fact using one of cited_urls; Feynman output is secondary research - confidence medium at best unless the cited page confirms it."
                        if urls
                        else "WARNING: Feynman returned no cited URLs - do not use any number from this answer. Verify with web_research/fetch_source first."
                    ),
                }
            error = f"feynman exited {proc.returncode}: {(proc.stderr or '').strip()[:800]}"
        except subprocess.TimeoutExpired:
            error = f"feynman timed out after {timeout}s"
        except OSError as exc:
            error = f"feynman could not start: {exc}"
        _log(run_id, {"tool": "feynman", "query": question, "at": now_iso(), "ok": False, "error": error})
    else:
        error = "Feynman CLI not found (set FEYNMAN_CMD or install: irm https://feynman.is/install.ps1 | iex)"
    fallback = tavily_search(question, run_id, depth="advanced", max_results=8)
    fallback["engine"] = "tavily-advanced (fallback)"
    fallback["feynman_error"] = error
    fallback["confidence_cap"] = "low"
    return fallback


def _retrieved_texts(run: dict, url: str) -> list[str]:
    """Page text/snippets retrieved for this URL (not the search engine's synthesised answer)."""
    texts = []
    for entry in run.get("research_log", []):
        for r in entry.get("results", []) or []:
            if r.get("url") == url:
                texts.append(r.get("content") or "")
    return texts


def record_fact(run_id: str, name: str, value, unit: str, source_url: str, confidence: str = "medium", note: str = "") -> dict:
    """Validate provenance, then store {value, unit, source_url, retrieved_at, confidence}."""
    run = store.load(run_id)
    warnings = []
    retrieved_at = None
    if source_url.startswith("company_pack://"):
        origin = "company"
    elif source_url.startswith("http"):
        origin = "web"
        texts = _retrieved_texts(run, source_url)
        if not texts:
            known = sorted({f["source_url"] for f in run["facts"]})
            if source_url not in known:
                return {
                    "ok": False,
                    "error": "source_url was not returned by any web_research/deep_research call in this run (or a curated table). Search first, then cite a retrieved URL.",
                }
        else:
            for entry in run["research_log"]:
                if any(r.get("url") == source_url for r in entry.get("results", []) or []):
                    retrieved_at = entry["at"]
            raw = str(value)
            nums = re.findall(r"\d+(?:[.,]\d+)?", raw)
            blob = " ".join(texts)
            if nums and not all(n in blob or n.replace(".", ",") in blob for n in nums):
                warnings.append("value not found verbatim in this URL's retrieved text (snippet/page) - confidence downgraded to low; call fetch_source(url) to read the full page and record again.")
                confidence = "low"
    else:
        return {"ok": False, "error": "source_url must be an http(s) URL or a company_pack:// URI"}
    fact = make_fact(name, value, unit, source_url, confidence=confidence, retrieved_at=retrieved_at, note=note, origin=origin)
    store.add_facts(run_id, [fact])
    return {"ok": True, "fact": fact, "warnings": warnings}
