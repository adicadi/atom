"""List models served by Nebius Token Factory and check NEBIUS_MODEL is among them.

Run: python scripts/list_models.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from flange_agent.llm import ChatClient  # noqa: E402


def main() -> None:
    from flange_agent import config

    if "--deepseek" in sys.argv:
        client = ChatClient(base_url=config.env("DEEPSEEK_BASE_URL", "https://api.deepseek.com"), api_key=config.env("DEEPSEEK_API_KEY") or None, model=config.env("DEEPSEEK_MODEL", "deepseek-chat"))
        print("DeepSeek models:", *client.list_models(), sep="\n  ")
        return
    client = ChatClient()
    models = client.list_models()
    nemotron = [m for m in models if "nemotron" in m.lower()]
    print("Nemotron models:", *nemotron, sep="\n  ")
    print(f"\nNEBIUS_MODEL={client.model!r}:", "FOUND" if client.model in models else "NOT FOUND - set NEBIUS_MODEL in .env to one of the ids above")


if __name__ == "__main__":
    main()
