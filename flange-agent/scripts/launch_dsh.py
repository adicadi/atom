"""Launch Atom/DSH web with the flange overlay, loading model keys from flange-agent/.env.

  python scripts/launch_dsh.py                 # Nebius/Nemotron + flange agent (default model unchanged)
  python scripts/launch_dsh.py --local-test    # also add the local Ollama stand-in as default model
  python scripts/launch_dsh.py --claude-test   # Claude (ANTHROPIC_API_KEY) as default model - stand-in, not Nemotron
  python scripts/launch_dsh.py --headless "task text"   # one headless task (JSON events to stdout)

Only DEEPSEEK_API_KEY / NEBIUS_API_KEY / ANTHROPIC_API_KEY are passed to DSH; Tavily/Feynman keys stay with the MCP server (.env).
Keys are never printed.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values

REPO = Path(__file__).resolve().parent.parent
ATOM = Path(os.environ.get("ATOM_REPO", REPO.parent if (REPO.parent / "apps" / "cli").is_dir() else REPO.parent / "atom"))
OVERLAY = REPO / "dsh" / "flange-agent.cordis.yml"
LOCAL = REPO / "dsh" / "flange-agent.local-test.cordis.yml"
CLAUDE = REPO / "dsh" / "flange-agent.claude-test.cordis.yml"


def main() -> None:
    env_file = dotenv_values(REPO / ".env")
    env = dict(os.environ)
    passed = []
    for key in ("DEEPSEEK_API_KEY", "NEBIUS_API_KEY", "ANTHROPIC_API_KEY"):
        if env_file.get(key):
            env[key] = env_file[key]
            passed.append(key)
    args = sys.argv[1:]
    patches = ["--patch", OVERLAY.as_posix()]
    if "--local-test" in args:
        args.remove("--local-test")
        patches += ["--patch", LOCAL.as_posix()]
        env.setdefault("OLLAMA_API_KEY", "ollama")
    if "--claude-test" in args:
        args.remove("--claude-test")
        patches += ["--patch", CLAUDE.as_posix()]
    if args and args[0] == "--headless":
        rest = args[1:]
        resume = []
        if "--session-id" in rest:  # continue an earlier headless session
            i = rest.index("--session-id")
            resume = ["--session-id", rest[i + 1]]
            del rest[i : i + 2]
        cmd = ["atom", "--profile", "headless", *patches, "--approval-policy", "never", "--json", *resume, " ".join(rest)]
    else:
        cmd = ["atom", "--profile", "web", *patches, *args]
    pnpm = shutil.which("pnpm") or "pnpm"
    print(f"keys passed to DSH: {passed or 'none'} | cwd: {ATOM}", file=sys.stderr)
    sys.exit(subprocess.call([pnpm, "-s", *cmd], cwd=ATOM, env=env))


if __name__ == "__main__":
    main()
