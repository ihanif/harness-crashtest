// Trace logger: one JSON object per line, append-only. `harness-learn` reads these to turn
// failures into eval cases, so log every model turn, tool call and verdict.
import { appendFileSync, mkdirSync, readFileSync } from "node:fs";
import { dirname } from "node:path";
import { randomUUID } from "node:crypto";

export type TraceFn = (event: string, data?: Record<string, unknown>) => void;

export function trace(path: string, run = randomUUID().slice(0, 12)): TraceFn & { run: string } {
  mkdirSync(dirname(path), { recursive: true });
  const fn = (event: string, data: Record<string, unknown> = {}) =>
    appendFileSync(path, JSON.stringify({ ts: Date.now() / 1000, run, event, ...data }) + "\n");
  return Object.assign(fn, { run });
}

export function read(path: string, run?: string): Record<string, any>[] {
  return readFileSync(path, "utf8").split("\n").filter(Boolean).map((l) => JSON.parse(l)).filter((r) => !run || r.run === run);
}

import { strict as assert } from "node:assert";

if (import.meta.main) {
  const { mkdtempSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const p = `${mkdtempSync(`${tmpdir()}/hk-`)}/traces/t.jsonl`;
  const a = trace(p), b = trace(p);
  a("tool", { name: "buy", allowed: false });
  b("done");
  assert.deepEqual(read(p).map((r) => r.event), ["tool", "done"]);
  assert.equal(read(p, a.run)[0].allowed, false);
  console.log("trace ok");
}
