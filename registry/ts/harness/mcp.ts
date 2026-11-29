// Load MCP servers over stdio and register their tools in a Registry.
//
// Config uses Claude Code's `.mcp.json` shape: {"mcpServers": {name: {"command", "args", "env"}}}.
// MCP tools are named `mcp__<server>__<tool>` and default to tier "external"; add
// `"tiers": {"<tool>": "read"}` to a server entry to relax known read-only tools.
// Only load configs you trust: a server runs with your permissions (BP-D3).
import { readFileSync } from "node:fs";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import type { Registry, Tier } from "./tools.ts";

type ServerConfig = { command: string; args?: string[]; env?: Record<string, string>; tiers?: Record<string, Tier> };

export async function loadMcp(configPath: string, registry: Registry): Promise<{ close: () => Promise<void> }> {
  const servers: Record<string, ServerConfig> = JSON.parse(readFileSync(configPath, "utf8")).mcpServers;
  const clients: Client[] = [];
  for (const [name, cfg] of Object.entries(servers)) {
    const client = new Client({ name: "harnesskit", version: "0.1.0" });
    await client.connect(new StdioClientTransport({ command: cfg.command, args: cfg.args ?? [], env: cfg.env }));
    clients.push(client);
    for (const t of (await client.listTools()).tools) {
      registry.add({
        name: `mcp__${name}__${t.name}`,
        description: t.description ?? t.name,
        schema: t.inputSchema,
        tier: cfg.tiers?.[t.name] ?? "external",
        fn: async (args) => {
          const r = await client.callTool({ name: t.name, arguments: args });
          const text = (r.content as any[]).filter((c) => c.type === "text").map((c) => c.text).join("\n");
          if (r.isError) throw new Error(text);
          return text;
        },
      });
    }
  }
  return { close: async () => void (await Promise.all(clients.map((c) => c.close()))) };
}

import { strict as assert } from "node:assert";

if (import.meta.main) {
  const { mkdtempSync, writeFileSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const { Registry } = await import("./tools.ts");
  const dir = mkdtempSync(`${tmpdir()}/hk-`);
  // The test server lives next to node_modules so its imports resolve.
  const server = new URL("../.mcp-test-server.mjs", import.meta.url).pathname;
  writeFileSync(server, `
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
const s = new McpServer({ name: "calc", version: "1" });
s.registerTool("add", { description: "Add two numbers.", inputSchema: { a: z.number(), b: z.number() } },
  async ({ a, b }) => ({ content: [{ type: "text", text: String(a + b) }] }));
await s.connect(new StdioServerTransport());
`);
  writeFileSync(`${dir}/.mcp.json`, JSON.stringify({ mcpServers: { calc: { command: process.execPath, args: [server], tiers: { add: "read" } } } }));
  const reg = new Registry();
  const mcp = await loadMcp(`${dir}/.mcp.json`, reg);
  try {
    const t = reg.tools.get("mcp__calc__add")!;
    assert.equal(t.tier, "read");
    assert.equal(t.description, "Add two numbers.");
    assert.equal(await t.fn({ a: 2, b: 3 }), "5");
  } finally {
    await mcp.close();
    (await import("node:fs")).rmSync(server);
  }
  console.log("mcp ok");
}
