"""Minimal stdio MCP client for tests and manual calls.

python tests/mcp_client.py list_windows
python tests/mcp_client.py get_state "{\"window\": \"Блокнот\"}"
"""
import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"


@asynccontextmanager
async def session(env: dict | None = None):
    params = StdioServerParameters(command=str(PYTHON), args=[str(ROOT / "server.py")],
                                   env=env if env is not None else dict(os.environ))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as s:
            await s.initialize()
            yield Caller(s)


class Caller:
    def __init__(self, s: ClientSession):
        self.s = s

    async def __call__(self, tool: str, **args) -> str:
        res = await self.s.call_tool(tool, args)
        return "\n".join(getattr(c, "text", "") for c in res.content)

    async def tools(self) -> list:
        return (await self.s.list_tools()).tools


async def _main():
    tool = sys.argv[1] if len(sys.argv) > 1 else "list_windows"
    args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    async with session() as call:
        print(await call(tool, **args))


if __name__ == "__main__":
    asyncio.run(_main())
