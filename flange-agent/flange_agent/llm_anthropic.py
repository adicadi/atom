"""Claude stand-in model for the benchmark (official Anthropic SDK).

Used only until Nebius keys are available - results are labelled "Claude stand-in, not Nemotron".
Credentials: ANTHROPIC_API_KEY from flange-agent/.env (loaded by config) or any credential the SDK
resolves itself (ANTHROPIC_AUTH_TOKEN, `ant auth login` profile).
"""
from __future__ import annotations

import time

import anthropic

from . import config
from .llm import Usage

# USD per 1M tokens (Anthropic first-party list prices; override with ANTHROPIC_PRICE_INPUT/OUTPUT_PER_M)
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}
# Models that take the server-side refusal fallback in its "default" form
FALLBACK_DEFAULT_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-opus-5", "claude-fable-5-1", "claude-fable-5-2"}


class AnthropicChatClient:
    """Same `chat(messages, usage) -> text` contract as llm.ChatClient.

    `messages` may start with a {"role": "system"} entry (moved to the top-level system prompt).
    After each call `last_assistant_content` holds the full response content (including thinking
    blocks), which the caller must append unchanged as the next assistant turn.
    """

    def __init__(self, model: str | None = None, effort: str | None = None, max_tokens: int = 16000):
        self.model = model or config.env("ANTHROPIC_MODEL", "claude-opus-5-5")
        self.effort = effort or config.env("ANTHROPIC_EFFORT", "high")
        self.max_tokens = max_tokens
        self.client = anthropic.Anthropic(max_retries=4)
        self.last_assistant_content: list | None = None
        p_in, p_out = PRICES.get(self.model, (0.0, 0.0))
        self.price_in = float(config.env("ANTHROPIC_PRICE_INPUT_PER_M", str(p_in)))
        self.price_out = float(config.env("ANTHROPIC_PRICE_OUTPUT_PER_M", str(p_out)))
        self.cost_usd = 0.0

    def chat(self, messages: list[dict], usage: Usage, retries: int = 0) -> str:
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        convo = [m for m in messages if m["role"] != "system"]
        kwargs: dict = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system,
            "messages": convo,
            "output_config": {"effort": self.effort},
            "cache_control": {"type": "ephemeral"},  # the long tool context repeats every round
        }
        if self.model in FALLBACK_DEFAULT_MODELS:
            kwargs["betas"] = ["server-side-fallback-2026-07-01"]
            kwargs["fallbacks"] = "default"
        t0 = time.perf_counter()
        try:
            resp = self.client.beta.messages.create(**kwargs)
        except anthropic.AuthenticationError as exc:
            raise RuntimeError("Anthropic authentication failed - check ANTHROPIC_API_KEY in .env") from exc
        except anthropic.BadRequestError as exc:
            raise RuntimeError(f"Anthropic rejected the request: {exc.message}") from exc
        except anthropic.APIStatusError as exc:
            raise RuntimeError(f"Anthropic API error {exc.status_code}: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise RuntimeError(f"Anthropic connection error: {exc}") from exc
        u = resp.usage
        cache_write = getattr(u, "cache_creation_input_tokens", 0) or 0
        cache_read = getattr(u, "cache_read_input_tokens", 0) or 0
        prompt = (u.input_tokens or 0) + cache_write + cache_read
        usage.add(prompt, u.output_tokens or 0, time.perf_counter() - t0)
        self.cost_usd += (
            (u.input_tokens or 0) * self.price_in + cache_write * 1.25 * self.price_in + cache_read * 0.10 * self.price_in + (u.output_tokens or 0) * self.price_out
        ) / 1e6
        self.last_assistant_content = [b.to_dict() for b in resp.content]
        if resp.stop_reason == "refusal":
            raise RuntimeError(f"model refused (category: {getattr(resp.stop_details, 'category', None)})")
        return "".join(b.text for b in resp.content if b.type == "text")
