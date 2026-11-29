// The agent loop (BP-L1): send history, run the tool calls, append results, repeat.
//
// History is append-only (BP-C8): each response is appended whole, thinking blocks included
// (BP-C10), and hook context goes in as text after the tool results. Nothing earlier is edited.
// The only rewrite is simple compaction, which replaces everything with one summary (BP-C9).
//
// `model(system, messages, tools)` takes and returns Anthropic-shaped objects; see model_anthropic.ts.
import * as checkpoint from "./checkpoint.ts";
import { compact, shouldCompact, type Message } from "./compaction.ts";
import { Block, Hooks } from "./hooks.ts";
import { check, policy as defaultPolicy, type Approver, type Policy } from "./permissions.ts";
import type { Registry } from "./tools.ts";
import type { Budget, Usage } from "./budget.ts";
import type { TraceFn } from "./trace.ts";

export type ModelResponse = { content: any[]; stop_reason: string | null; usage?: Usage };
export type Model = (system: string, messages: Message[], tools: object[]) => Promise<ModelResponse>;

export type RunOpts = {
  model: Model;
  tools: Registry;
  system?: string;
  policy?: Policy;
  hooks?: Hooks;
  budget?: Budget;
  trace?: TraceFn;
  approve?: Approver;
  checkpointPath?: string;
  window?: number;
  maxTurns?: number;
};

const text = (content: any[]) => content.filter((b) => b?.type === "text").map((b) => b.text).join("");

async function call(block: any, o: Required<Pick<RunOpts, "tools" | "policy" | "hooks" | "approve" | "trace">>) {
  const name: string = block.name;
  const args: Record<string, unknown> = { ...block.input };
  const result = (out: unknown, error = false) => ({
    type: "tool_result", tool_use_id: block.id, content: typeof out === "string" ? out : JSON.stringify(out), is_error: error,
  });
  const tool = o.tools.tools.get(name);
  if (!tool) return { result: result(`unknown tool ${name}`, true), ctx: [] };
  try { // hooks run before rules and may rewrite args; a hook can block but never override a deny (BP-P5)
    await o.hooks.emit("pre_tool", { name, args, tier: tool.tier });
  } catch (e) {
    if (!(e instanceof Block)) throw e;
    o.trace("tool_blocked", { name, args, reason: e.message });
    return { result: result(`blocked: ${e.message}`, true), ctx: [] };
  }
  const [ok, why] = await check(o.policy, tool, args, o.approve);
  if (!ok) {
    o.trace("tool_denied", { name, args, tier: tool.tier, reason: why });
    return { result: result(`permission denied: ${why}`, true), ctx: [] };
  }
  let out: unknown, error = false;
  try {
    out = await tool.fn(args);
  } catch (e) {
    out = `${(e as Error).name}: ${(e as Error).message}`;
    error = true;
  }
  o.trace("tool", { name, args, tier: tool.tier, error, output: String(out).slice(0, 2000) });
  return { result: result(out ?? "", error), ctx: await o.hooks.emit("post_tool", { name, args, output: out, error }) };
}

export async function run(task: string, opts: RunOpts): Promise<string> {
  const { model, tools, system = "", budget, checkpointPath, window = 1_000_000, maxTurns = 100 } = opts;
  const o = {
    tools,
    policy: opts.policy ?? defaultPolicy(),
    hooks: opts.hooks ?? new Hooks(),
    trace: opts.trace ?? (() => {}),
    approve: opts.approve ?? (() => false), // no approver means "ask" is "no"
  };
  const schemas = tools.schemas(); // frozen for the session: changing tools mid-run breaks the cache and thinking binding

  const state = checkpointPath ? checkpoint.load<{ messages: Message[] }>(checkpointPath) : undefined;
  let messages: Message[];
  if (state) {
    messages = state.messages;
    o.trace("resume", { messages: messages.length });
  } else {
    messages = [{ role: "user", content: [task, ...(await o.hooks.emit("session_start", { task }))].join("\n\n") }];
    o.trace("start", { task });
  }
  const save = () => checkpointPath && checkpoint.save(checkpointPath, { messages });

  for (let turn = 0; turn < maxTurns; turn++) {
    budget?.check();
    let resp!: ModelResponse;
    for (let attempt = 0; ; attempt++) { // a cut stream parses as an empty reply with no stop reason: retry it
      resp = await model(system, messages, schemas);
      budget?.add(resp.usage ?? {});
      o.trace("model", { turn, stop_reason: resp.stop_reason, usage: resp.usage ?? {} });
      if (resp.stop_reason != null) break;
      if (attempt === 2) {
        save();
        throw new Error("incomplete model response (stop_reason is null) three times; the stream keeps getting cut");
      }
    }
    const usage = resp.usage ?? {};
    messages.push({ role: "assistant", content: resp.content });
    if (resp.stop_reason === "refusal") {
      save();
      throw new Error(`model refused: ${text(resp.content).slice(0, 500)}`);
    }

    const calls = resp.content.filter((b) => b?.type === "tool_use");
    if (!calls.length) {
      const final = text(resp.content);
      try {
        await o.hooks.emit("stop", { text: final, messages });
      } catch (e) {
        if (!(e instanceof Block)) throw e;
        o.trace("stop_blocked", { reason: e.message }); // not verified yet: keep going (BP-H3)
        messages.push({ role: "user", content: `You are not done: ${e.message}` });
        save();
        continue;
      }
      o.trace("done", { text: final.slice(0, 2000) });
      save();
      return final;
    }

    const results: object[] = [], extra: string[] = [];
    for (const block of calls) {
      const { result, ctx } = await call(block, o);
      results.push(result);
      extra.push(...ctx);
    }
    // All results go back in one user message; hook context rides after them as text.
    messages.push({ role: "user", content: [...results, ...extra.map((t) => ({ type: "text", text: t }))] });

    const used = (usage.input_tokens ?? 0) + (usage.cache_creation_input_tokens ?? 0) + (usage.cache_read_input_tokens ?? 0) + (usage.output_tokens ?? 0);
    if (shouldCompact(used, window)) {
      try {
        await o.hooks.emit("pre_compact", { messages });
        messages = await compact(messages, async (m) => text((await model(system, m, schemas)).content));
        o.trace("compact", { tokens_before: used });
      } catch (e) {
        if (!(e instanceof Block)) throw e;
        o.trace("compact_skipped", { reason: e.message });
      }
    }
    save();
  }
  throw new Error(`no answer after ${maxTurns} turns`);
}

import { strict as assert } from "node:assert";

if (import.meta.main) {
  const { mkdtempSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const { Registry } = await import("./tools.ts");

  const obj = { type: "object", properties: {}, required: [] };
  const reg = new Registry()
    .add({ name: "add", description: "Add.", tier: "read", schema: obj, fn: ({ a, b }) => a + b })
    .add({ name: "buy", description: "Buy.", tier: "irreversible", key: "sku", schema: obj, fn: () => { throw new Error("must never run unattended"); } });

  const lens: number[] = [];
  const scripted = (...turns: any[][]): Model => {
    let i = 0;
    return async (_s, m) => (lens.push(m.length), { content: turns[i++], stop_reason: "end_turn", usage: { input_tokens: 10, output_tokens: 5 } });
  };
  const use = (id: string, name: string, input: object) => ({ type: "tool_use", id, name, input });
  const txt = (t: string) => [{ type: "text", text: t }];

  const stops: string[] = [];
  const hooks = new Hooks()
    .on("stop", ({ text }) => { stops.push(text); if (stops.length === 1) throw new Block("run the tests first"); })
    .on("post_tool", ({ name }) => `note after ${name}`);

  const dir = mkdtempSync(`${tmpdir()}/hk-`);
  const events: string[] = [];
  const out = await run("add then buy", {
    tools: reg, hooks, policy: defaultPolicy({ mode: "never" }), trace: (e) => void events.push(e),
    checkpointPath: `${dir}/s.json`,
    model: scripted([use("1", "add", { a: 2, b: 3 }), use("2", "buy", { sku: "X" })], txt("early"), txt("final")),
  });
  assert.equal(out, "final");
  assert.deepEqual(stops, ["early", "final"]);
  assert.ok(events.includes("tool_denied") && events.includes("stop_blocked") && events.at(-1) === "done");
  const msgs = checkpoint.load(`${dir}/s.json`).messages;
  const results = msgs[2].content;
  assert.equal(results[0].content, "5");
  assert.ok(results[1].is_error && results[1].content.includes("denied"));
  assert.deepEqual(results[2], { type: "text", text: "note after add" });
  assert.deepEqual(lens, [...new Set(lens)].sort((a, b) => a - b)); // append-only: history only grows

  lens.length = 0; // resume continues the same history
  await run("ignored", { tools: reg, checkpointPath: `${dir}/s.json`, model: scripted(txt("again")) });
  assert.deepEqual(lens, [msgs.length]);

  const seen: Message[][] = []; // compaction fires after a tool round once the window is nearly full
  const turns = [[use("9", "add", { a: 1, b: 1 })], txt("SUMMARY"), txt("done")];
  let k = 0;
  const big: Model = async (_s, m) => (seen.push([...m]), { content: turns[k++], stop_reason: "end_turn", usage: { input_tokens: 990_000 } });
  assert.equal(await run("go", { tools: reg, model: big }), "done");
  assert.equal(seen.at(-1)!.length, 1);
  assert.match(seen.at(-1)![0].content as string, /SUMMARY/);

  const cut: Model = async () => ({ content: [], stop_reason: null, usage: {} });
  await assert.rejects(run("go", { tools: reg, model: cut }), /incomplete/);
  let n = 0;
  const once: Model = async () => (n++ ? { content: txt("recovered"), stop_reason: "end_turn" } : { content: [], stop_reason: null });
  assert.equal(await run("go", { tools: reg, model: once }), "recovered");
  console.log("loop ok");
}
