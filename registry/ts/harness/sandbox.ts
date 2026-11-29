// Run shell commands with a timeout, a scrubbed environment and capped output.
//
// Local mode is a convenience, not a boundary: the command runs as you. Pass `image` to run
// inside Docker with no network and only `cwd` mounted, the strongest practical option (BP-P7).
import { spawnSync } from "node:child_process";
import { resolve } from "node:path";

const SAFE_ENV = ["PATH", "HOME", "LANG", "TERM", "TMPDIR"];

export type RunOpts = { cwd?: string; timeout?: number; image?: string; network?: boolean; env?: Record<string, string>; maxOutput?: number };

// ponytail: spawnSync blocks the event loop while the command runs; switch to spawn if tools run in parallel.
export function run(cmd: string, { cwd = ".", timeout = 120, image, network = false, env = {}, maxOutput = 30_000 }: RunOpts = {}) {
  const argv = image
    ? ["docker", "run", "--rm", "-v", `${resolve(cwd)}:/work`, "-w", "/work", ...(network ? [] : ["--network", "none"]),
       ...Object.entries(env).flatMap(([k, v]) => ["-e", `${k}=${v}`]), image, "sh", "-c", cmd]
    : ["sh", "-c", cmd];
  // Secrets live in the parent's env; the child only sees SAFE_ENV plus what you pass.
  const childEnv = { ...Object.fromEntries(SAFE_ENV.filter((k) => process.env[k]).map((k) => [k, process.env[k]!])), ...env };
  const p = spawnSync(argv[0], argv.slice(1), { cwd, env: childEnv, timeout: timeout * 1000, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
  if (p.error && (p.error as NodeJS.ErrnoException).code === "ETIMEDOUT") return { code: 124, output: `timed out after ${timeout}s` };
  let out = (p.stdout ?? "") + (p.stderr ?? "");
  if (out.length > maxOutput) {
    const half = Math.floor(maxOutput / 2);
    out = `${out.slice(0, half)}\n... [${out.length - maxOutput} chars cut] ...\n${out.slice(-half)}`;
  }
  return { code: p.status ?? 1, output: out };
}

import { strict as assert } from "node:assert";

if (import.meta.main) {
  process.env.SECRET_TOKEN = "leak";
  assert.equal(run("echo hi").output.trim(), "hi");
  assert.ok(!run("env").output.includes("leak"));
  assert.equal(run("echo $X", { env: { X: "y" } }).output.trim(), "y");
  assert.equal(run("sleep 5", { timeout: 0.2 }).code, 124);
  const big = run(`node -e 'console.log("a".repeat(50000))'`, { maxOutput: 1000 }).output;
  assert.ok(big.includes("chars cut") && big.length < 1100);
  assert.equal(run("exit 3").code, 3);
  console.log("sandbox ok");
}
