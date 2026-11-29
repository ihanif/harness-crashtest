// Hook bus (BP-H1..H4).
//
// Events and payloads:
//   session_start {task}                      return text to add to the first message
//   pre_tool      {name, args, tier}          throw Block to stop the call; mutate `args` to rewrite it
//   post_tool     {name, args, output, error} return text the model sees after the tool results
//   pre_compact   {messages}                  throw Block to skip this compaction
//   stop          {text, messages}            throw Block("why") to refuse to stop: "done means verified" (BP-H3)
//
// A handler that crashes on a blocking event blocks (fail closed, BP-P6); elsewhere it is skipped.

export type HookEvent = "session_start" | "pre_tool" | "post_tool" | "pre_compact" | "stop";
type Handler = (payload: any) => unknown;

const BLOCKING = new Set<HookEvent>(["pre_tool", "pre_compact", "stop"]);
export const MAX_CONTEXT = 10_000; // per handler, so one noisy hook cannot flood the context (BP-H4)

export class Block extends Error {}

export class Hooks {
  private handlers = new Map<HookEvent, Handler[]>();

  on(event: HookEvent, fn: Handler): this {
    this.handlers.set(event, [...(this.handlers.get(event) ?? []), fn]);
    return this;
  }

  async emit(event: HookEvent, payload: Record<string, unknown>): Promise<string[]> {
    const context: string[] = [];
    for (const fn of this.handlers.get(event) ?? []) {
      let out: unknown;
      try {
        out = await fn(payload);
      } catch (e) {
        if (e instanceof Block) throw e;
        if (BLOCKING.has(event)) throw new Block(`hook ${fn.name || "anonymous"} failed: ${e}`);
        continue;
      }
      if (typeof out === "string" && out) context.push(out.slice(0, MAX_CONTEXT));
    }
    return context;
  }
}

import { strict as assert } from "node:assert";

if (import.meta.main) {
  const h = new Hooks()
    .on("pre_tool", ({ args }) => {
      if (String(args.target).includes("prod")) throw new Block("never touch prod");
      args.target = String(args.target).trim();
    })
    .on("post_tool", () => "x".repeat(20_000))
    .on("stop", () => { throw new Error("boom"); });

  const args = { target: " staging " };
  await h.emit("pre_tool", { name: "deploy", args, tier: "external" });
  assert.equal(args.target, "staging");
  await assert.rejects(h.emit("pre_tool", { name: "deploy", args: { target: "prod" } }), /prod/);
  assert.equal((await h.emit("post_tool", {}))[0].length, MAX_CONTEXT);
  await assert.rejects(h.emit("stop", {}), Block);
  console.log("hooks ok");
}
