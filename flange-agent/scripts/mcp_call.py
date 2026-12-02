"""Call one tool on the flange MCP server over stdio (lets a human or stand-in model drive the agent step by step).

  python scripts/mcp_call.py <tool> '<json args>'          (or @file.json for args)
State lives on disk (FLANGE_RUNS_DIR), so calls can be spread over many invocations.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

ROOT = Path(__file__).resolve().parent.parent


async def main() -> None:
    tool = sys.argv[1]
    raw = sys.argv[2] if len(sys.argv) > 2 else "{}"
    args = json.loads(Path(raw[1:]).read_text(encoding="utf-8") if raw.startswith("@") else raw)
    params = StdioServerParameters(command=sys.executable, args=["-m", "flange_agent.server"], env={**os.environ, "PYTHONUTF8": "1"}, cwd=str(ROOT))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            res = await session.call_tool(tool, args)
            sc = getattr(res, "structured_content", None)
            if sc is not None:
                out = sc.get("result", sc) if isinstance(sc, dict) and set(sc) == {"result"} else sc
                print(json.dumps(out, indent=1, ensure_ascii=False, default=str))
            else:
                print("\n".join(getattr(c, "text", str(c)) for c in res.content))


if __name__ == "__main__":
    asyncio.run(main())
