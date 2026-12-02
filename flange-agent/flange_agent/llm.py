"""Minimal OpenAI-compatible chat client (Nebius Token Factory) with token/cost accounting."""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field

import httpx

from . import config


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    calls: int = 0
    seconds: float = 0.0
    calls_log: list = field(default_factory=list)

    def add(self, p: int, c: int, s: float) -> None:
        self.prompt_tokens += p
        self.completion_tokens += c
        self.calls += 1
        self.seconds += s
        self.calls_log.append({"prompt_tokens": p, "completion_tokens": c, "seconds": round(s, 2)})

    def cost_usd(self, price_in: float, price_out: float) -> float:
        return self.prompt_tokens / 1e6 * price_in + self.completion_tokens / 1e6 * price_out


class ChatClient:
    def __init__(self, base_url: str | None = None, api_key: str | None = None, model: str | None = None, temperature: float = 0.2, max_tokens: int = 6000):
        if base_url is None:  # Nebius defaults; the Nebius key is only ever sent to the Nebius endpoint
            self.base_url = config.env("NEBIUS_BASE_URL", "https://api.tokenfactory.nebius.com/v1/").rstrip("/")
            self.api_key = api_key or config.env("NEBIUS_API_KEY")
            self.model = model or config.env("NEBIUS_MODEL", "nvidia/Nemotron-3.5-Super-VL")
            missing = "NEBIUS_API_KEY"
        else:  # any other endpoint must be given its own key explicitly
            self.base_url = base_url.rstrip("/")
            self.api_key = api_key
            self.model = model
            missing = f"API key for {self.base_url}"
        self.temperature = temperature
        self.max_tokens = max_tokens
        if not self.api_key:
            raise RuntimeError(f"{missing} not set (put it in .env)")

    def chat(self, messages: list[dict], usage: Usage, retries: int = 3) -> str:
        body = {"model": self.model, "messages": messages, "temperature": self.temperature, "max_tokens": self.max_tokens}
        last_exc: Exception | None = None
        for attempt in range(retries):
            t0 = time.perf_counter()
            try:
                resp = httpx.post(f"{self.base_url}/chat/completions", json=body, headers={"Authorization": f"Bearer {self.api_key}"}, timeout=300)
                if resp.status_code in (429, 500, 502, 503, 504):
                    raise httpx.HTTPStatusError(f"{resp.status_code}", request=resp.request, response=resp)
                resp.raise_for_status()
                data = resp.json()
                u = data.get("usage") or {}
                usage.add(int(u.get("prompt_tokens", 0)), int(u.get("completion_tokens", 0)), time.perf_counter() - t0)
                return data["choices"][0]["message"].get("content") or ""
            except (httpx.HTTPError, KeyError, ValueError) as exc:
                last_exc = exc
                time.sleep(2 * (attempt + 1))
        raise RuntimeError(f"chat request failed after {retries} attempts: {last_exc}")

    def list_models(self) -> list[str]:
        resp = httpx.get(f"{self.base_url}/models", headers={"Authorization": f"Bearer {self.api_key}"}, timeout=60)
        resp.raise_for_status()
        return sorted(m["id"] for m in resp.json().get("data", []))


def extract_json(text: str) -> dict | None:
    """First balanced JSON object in a model reply (handles ```json fences and reasoning preambles)."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.S)
    candidates = [fence.group(1)] if fence else []
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                esc = (ch == "\\") and not esc
                if ch == '"' and not esc:
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    candidates.append(text[start : i + 1])
                    break
        start = text.find("{", start + 1) if not candidates else -1
    for c in candidates:
        try:
            obj = json.loads(c)
            if isinstance(obj, dict):
                return obj.get("spec", obj) if isinstance(obj.get("spec"), dict) else obj
        except json.JSONDecodeError:
            continue
    return None
