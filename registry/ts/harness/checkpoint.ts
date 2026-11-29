// Checkpoint and resume (BP-R5). Writes are atomic, so a crash mid-save keeps the last good state.
import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";

export function save(path: string, state: unknown) {
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(`${path}.tmp`, JSON.stringify(state));
  renameSync(`${path}.tmp`, path);
}

export function load<T = any>(path: string, fallback?: T): T | undefined {
  return existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : fallback;
}

import { strict as assert } from "node:assert";

if (import.meta.main) {
  const { mkdtempSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const p = `${mkdtempSync(`${tmpdir()}/hk-`)}/run/state.json`;
  assert.equal(load(p), undefined);
  save(p, { step: 3 });
  assert.deepEqual(load(p), { step: 3 });
  assert.ok(!existsSync(`${p}.tmp`));
  console.log("checkpoint ok");
}
