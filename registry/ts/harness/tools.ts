// Tool registry: functions become model-callable tools, each with a side-effect tier.
// Tiers (BP-P1): read < write < external < irreversible. The permission gate decides per tier.
// `key` names the argument that permission rules match against, e.g. "command" for a shell tool.
// `path` names the argument that is a filesystem path; the gate confines it to the policy roots.

export const TIERS = ["read", "write", "external", "irreversible"] as const;
export type Tier = (typeof TIERS)[number];

export type Tool = {
  name: string;
  description: string;
  schema: Record<string, unknown>; // JSON Schema for the input object
  tier: Tier;
  key?: string;
  path?: string;
  fn: (args: any) => unknown;
};

export class Registry {
  tools = new Map<string, Tool>();

  add(tool: Tool): this {
    if (!TIERS.includes(tool.tier)) throw new Error(`unknown tier ${tool.tier}`);
    this.tools.set(tool.name, tool);
    return this;
  }

  // Insertion order, so the tools prefix stays byte-identical across requests (BP-C5).
  schemas() {
    return [...this.tools.values()].map((t) => ({ name: t.name, description: t.description, input_schema: t.schema }));
  }
}

import { strict as assert } from "node:assert";

if (import.meta.main) {
  const r = new Registry().add({
    name: "buy", description: "Buy stock.", tier: "irreversible", key: "sku",
    schema: { type: "object", properties: { sku: { type: "string" } }, required: ["sku"] }, fn: () => "ok",
  });
  assert.deepEqual(r.schemas()[0].name, "buy");
  assert.throws(() => r.add({ ...r.tools.get("buy")!, tier: "nope" as Tier }));
  console.log("tools ok");
}
