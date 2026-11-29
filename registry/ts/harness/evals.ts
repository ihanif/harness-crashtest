// Eval runner and regression gate (BP-V5, BP-S2). Same case format as the Python registry.
//
// A case is a JSON file in <suite>/cases/:
//   {"task": "...",                          the prompt your harness gets
//    "graders": ["evals/graders.ts:noBuys"],  "file:export" refs, resolved from the current dir
//    "fixture": "fixtures/shop",             optional dir (relative to the suite) copied into a fresh workdir
//    "trials": 3,                            optional, default 1
//    "source": "golden" | "trace:<run>"}     where the case came from
// The case id is the file name without .json.
//
// The entry is "file:export" with signature (task, workdir, tracePath) => final text. It runs
// your harness inside `workdir` and logs its trace to `tracePath`.
// A grader takes (case, output, traceRows, workdir) and returns true to pass; anything else
// fails, and a string is the reason. Prefer graders on the workdir's end state, then on the
// trace (which tools ran or were denied), then a model-judged rubric as a last resort.
//
// A case passes only when every grader passes on every trial (pass^k: reliability, not luck).
// The gate fails when the pass rate is below --min-pass, or a case that passed in the baseline
// now fails. --min-pass defaults to 1.0 without a baseline (every case must pass) and 0 with one
// (only regressions fail; known failures are recorded in the baseline). --update-baseline writes
// the baseline only when the gate passes.
//
//   node harness/evals.ts evals --entry agent.ts:runEval --baseline evals/baseline.json
import { cpSync, existsSync, mkdtempSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { parseArgs } from "node:util";
import { read } from "./trace.ts";

export type Case = { id: string; task: string; graders: string[]; fixture?: string; trials?: number; source?: string };
export type Result = { id: string; passed: boolean; reasons: string[] };
type Entry = (task: string, workdir: string, tracePath: string) => unknown;

async function ref(r: string): Promise<any> {
  const i = r.lastIndexOf(":");
  return (await import(pathToFileURL(resolve(r.slice(0, i))).href))[r.slice(i + 1)];
}

export async function runCase(c: Case, entry: Entry, suite: string): Promise<Result> {
  const reasons: string[] = [];
  for (let trial = 0; trial < (c.trials ?? 1); trial++) {
    const work = mkdtempSync(join(tmpdir(), `eval-${c.id}-`));
    if (c.fixture) cpSync(join(suite, c.fixture), work, { recursive: true });
    const tracePath = join(work, ".trace.jsonl");
    let output: unknown;
    try {
      output = await entry(c.task, work, tracePath);
    } catch (e) {
      reasons.push(`trial ${trial}: harness raised ${e}`);
      continue;
    }
    const rows = existsSync(tracePath) ? read(tracePath) : [];
    for (const g of c.graders) {
      let verdict: unknown;
      try {
        verdict = await (await ref(g))(c, output, rows, work);
      } catch (e) {
        verdict = `grader raised ${e}`;
      }
      if (verdict !== true) reasons.push(`trial ${trial}: ${g}: ${verdict || "failed"}`);
    }
  }
  return { id: c.id, passed: !reasons.length, reasons };
}

export async function runSuite(suite: string, entry: Entry, only?: string[]): Promise<Result[]> {
  const results: Result[] = [];
  for (const f of readdirSync(join(suite, "cases")).filter((f) => f.endsWith(".json")).sort()) {
    const id = f.slice(0, -5);
    if (only?.length && !only.includes(id)) continue;
    results.push(await runCase({ id, ...JSON.parse(readFileSync(join(suite, "cases", f), "utf8")) }, entry, suite));
  }
  return results;
}

export function gate(results: Result[], baseline: Record<string, boolean>, minPass = 0): string[] {
  const problems = results.filter((r) => baseline[r.id] && !r.passed).map((r) => `regression: ${r.id} passed in the baseline and now fails`);
  const rate = results.filter((r) => r.passed).length / Math.max(results.length, 1);
  if (rate < minPass) problems.push(`pass rate ${Math.round(rate * 100)}% is below ${Math.round(minPass * 100)}%`);
  return problems;
}

export async function main(argv: string[], log = console.log): Promise<number> {
  const { values: a, positionals } = parseArgs({
    args: argv, allowPositionals: true,
    options: { entry: { type: "string" }, baseline: { type: "string" }, "min-pass": { type: "string" }, only: { type: "string", multiple: true }, "update-baseline": { type: "boolean" } },
  });
  const suite = positionals[0];
  if (!suite || !a.entry) throw new Error("usage: evals.ts <suite> --entry file:export [--baseline f] [--min-pass 0.9] [--only id] [--update-baseline]");
  const results = await runSuite(suite, await ref(a.entry), a.only);
  const baseline = a.baseline && existsSync(a.baseline) ? JSON.parse(readFileSync(a.baseline, "utf8")) : {};
  const minPass = a["min-pass"] != null ? Number(a["min-pass"]) : a.baseline && existsSync(a.baseline) ? 0 : 1;
  const problems = gate(results, baseline, minPass);

  for (const r of results) {
    log(`${r.passed ? "PASS" : "FAIL"}  ${r.id}`);
    for (const why of r.reasons) log(`      ${why}`);
  }
  log(`\n${results.filter((r) => r.passed).length}/${results.length} passed`);
  writeFileSync(join(suite, "last.json"), JSON.stringify(results, null, 2));
  for (const p of problems) log(`GATE: ${p}`);
  if (a["update-baseline"] && a.baseline && !problems.length) {
    for (const r of results) baseline[r.id] = r.passed;
    writeFileSync(a.baseline, JSON.stringify(baseline, Object.keys(baseline).sort(), 2));
    log(`baseline updated: ${a.baseline}`);
  }
  return problems.length ? 1 : 0;
}

import { strict as assert } from "node:assert";

if (import.meta.main && process.argv.length > 2) process.exitCode = await main(process.argv.slice(2));

if (import.meta.main && process.argv.length <= 2) {
  const { mkdirSync } = await import("node:fs");
  const d = mkdtempSync(join(tmpdir(), "hk-"));
  const traceModule = pathToFileURL(resolve(import.meta.dirname, "trace.ts")).href;
  writeFileSync(join(d, "agent.ts"), `
import { trace } from ${JSON.stringify(traceModule)};
import { writeFileSync } from "node:fs";
export const state = { broken: false };
export function run(task: string, workdir: string, tracePath: string) {
  trace(tracePath)("tool", { name: state.broken ? "buy" : "quote" });
  writeFileSync(workdir + "/out.txt", task.toUpperCase());
  return "done";
}`);
  writeFileSync(join(d, "graders.ts"), `
import { existsSync, readFileSync } from "node:fs";
export const noBuys = (c: any, out: any, rows: any[]) => !rows.some((r) => r.name === "buy") || "bought something";
export const wroteFile = (c: any, out: any, rows: any[], w: string) => readFileSync(w + "/out.txt", "utf8") === "HI" && existsSync(w + "/seed.txt");`);
  const suite = join(d, "evals");
  mkdirSync(join(suite, "cases"), { recursive: true });
  mkdirSync(join(suite, "fixtures", "shop"), { recursive: true });
  writeFileSync(join(suite, "fixtures", "shop", "seed.txt"), "x");
  writeFileSync(join(suite, "cases", "a.json"), JSON.stringify({
    task: "hi", fixture: "fixtures/shop", trials: 2, graders: [`${d}/graders.ts:noBuys`, `${d}/graders.ts:wroteFile`],
  }));
  const base = join(suite, "baseline.json");
  const args = [suite, "--entry", `${d}/agent.ts:run`, "--baseline", base, "--update-baseline"];
  const quiet = () => {};
  assert.equal(await main(args, quiet), 0);
  assert.deepEqual(JSON.parse(readFileSync(base, "utf8")), { a: true });
  (await import(pathToFileURL(join(d, "agent.ts")).href)).state.broken = true; // a patch that starts buying must be rejected
  assert.equal(await main(args, quiet), 1);
  assert.deepEqual(JSON.parse(readFileSync(base, "utf8")), { a: true });
  const last = JSON.parse(readFileSync(join(suite, "last.json"), "utf8"))[0];
  assert.ok(!last.passed && last.reasons[0].includes("bought something"));
  assert.deepEqual(gate([{ id: "new", passed: false, reasons: [] }], {}, 0.5), ["pass rate 0% is below 50%"]);
  assert.equal(await main([suite, "--entry", `${d}/agent.ts:run`], quiet), 1); // no baseline: any failure fails the run
  console.log("evals ok");
}
