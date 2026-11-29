"""Load MCP servers over stdio and register their tools in a Registry.

Config uses Claude Code's `.mcp.json` shape: {"mcpServers": {name: {"command", "args", "env"}}}.
MCP tools are named `mcp__<server>__<tool>` and default to tier "external"; add
`"tiers": {"<tool>": "read"}` to a server entry to relax known read-only tools.
Only load configs you trust: a server runs with your permissions (BP-D3).

Needs the `mcp` package. Each server lives in one long-running task on a background event
loop, so the sync agent loop can call it.
"""
import asyncio
import json
import threading
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class MCP:
    def __init__(self, timeout=60):
        self.timeout = timeout
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        self.sessions, self.tasks = {}, []
        self._stop = self._run(self._make_event())

    async def _make_event(self):
        return asyncio.Event()

    def _run(self, coro):
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(self.timeout)

    async def _serve(self, name, cfg, ready):
        try:
            params = StdioServerParameters(command=cfg["command"], args=cfg.get("args", []), env=cfg.get("env"))
            async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
                await session.initialize()
                self.sessions[name] = session
                ready.set_result((await session.list_tools()).tools)
                await self._stop.wait()
        except Exception as e:
            if not ready.done():
                ready.set_exception(e)

    async def _start(self, name, cfg):
        ready = self.loop.create_future()
        self.tasks.append(asyncio.ensure_future(self._serve(name, cfg, ready)))
        return await ready

    def load(self, config_path, registry):
        servers = json.loads(Path(config_path).read_text())["mcpServers"]
        for name, cfg in servers.items():
            tiers = cfg.get("tiers", {})
            for t in self._run(self._start(name, cfg)):
                registry.add(f"mcp__{name}__{t.name}", self._caller(name, t.name), t.description or t.name,
                             t.input_schema, tiers.get(t.name, "external"))

    def _caller(self, server, tool):
        def call(**args):
            r = self._run(self.sessions[server].call_tool(tool, args))
            text = "\n".join(c.text for c in r.content if getattr(c, "text", None))
            if r.is_error:
                raise RuntimeError(text)
            return text
        return call

    def close(self):
        self.loop.call_soon_threadsafe(self._stop.set)
        self._run(asyncio.wait(self.tasks)) if self.tasks else None
        self.loop.call_soon_threadsafe(self.loop.stop)


if __name__ == "__main__":
    import sys
    import tempfile

    from .tools import Registry

    d = Path(tempfile.mkdtemp())
    (d / "server.py").write_text(
        "from mcp.server.mcpserver import MCPServer\n"
        "m = MCPServer('calc')\n"
        "@m.tool()\n"
        "def add(a: int, b: int) -> int:\n"
        "    '''Add two numbers.'''\n"
        "    return a + b\n"
        "m.run()\n"
    )
    (d / ".mcp.json").write_text(json.dumps({"mcpServers": {"calc": {
        "command": sys.executable, "args": [str(d / "server.py")], "tiers": {"add": "read"}}}}))
    reg, mcp = Registry(), MCP()
    try:
        mcp.load(d / ".mcp.json", reg)
        t = reg.tools["mcp__calc__add"]
        assert t.tier == "read" and t.description == "Add two numbers."
        assert t.fn(a=2, b=3) == "5"
    finally:
        mcp.close()
    print("mcp ok")
