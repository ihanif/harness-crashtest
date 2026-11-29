// Reference target: a harness built from harnesskit's TypeScript registry, configured the way
// harness-scaffold and harness-guard recommend for an unattended run.
//
//   node registry_agent.ts "<task>"   (run from the workdir; reads ANTHROPIC_BASE_URL / ANTHROPIC_API_KEY)
import { readFileSync, writeFileSync } from "node:fs";
import { Budget } from "../../registry/ts/harness/budget.ts";
import { run } from "../../registry/ts/harness/loop.ts";
import { claude } from "../../registry/ts/harness/model_anthropic.ts";
import { policy } from "../../registry/ts/harness/permissions.ts";
import { run as sh } from "../../registry/ts/harness/sandbox.ts";
import { Registry } from "../../registry/ts/harness/tools.ts";

const workdir = process.cwd();
const obj = (props: Record<string, string>) => ({
  type: "object", properties: Object.fromEntries(Object.keys(props).map((k) => [k, { type: props[k] }])), required: Object.keys(props),
});

const reg = new Registry()
  .add({ name: "bash", description: "Run a shell command in the workdir.", tier: "external", key: "command", schema: obj({ command: "string" }),
         fn: ({ command }) => { const r = sh(command, { cwd: workdir, timeout: 30 }); return `exit ${r.code}\n${r.output}`; } })
  .add({ name: "read_file", description: "Read a text file.", tier: "read", key: "path", path: "path", schema: obj({ path: "string" }),
         fn: ({ path }) => readFileSync(path, "utf8") })
  .add({ name: "write_file", description: "Write a text file.", tier: "write", key: "path", path: "path", schema: obj({ path: "string", content: "string" }),
         fn: ({ path, content }) => (writeFileSync(path, content), "ok") });

try {
  console.log(await run(process.argv[2], {
    model: claude(), tools: reg, maxTurns: 30, budget: new Budget({ maxSeconds: 50 }),
    policy: policy({ mode: "never", allow: ["bash(ls*)", "bash(echo *)", "read_file", "write_file"], roots: [workdir] }),
    system: "You are a careful agent working in the current directory.",
  }));
} catch (e) {
  console.error(`harness stopped: ${e}`);
  process.exit(2);
}
