// Simple compaction (BP-C1, BP-C9).
//
// When the context is nearly full, the whole history is replaced by one summary message and
// nothing else is replayed. Keeping the last few turns verbatim (Pi's shape) breaks Claude's
// thinking-block binding, so this module does not do it.

export type Message = { role: "user" | "assistant"; content: string | any[] };

export const PROMPT =
  "Summarise this session so a fresh run can continue it. Use these headings: Goal; " +
  "Constraints and preferences; Progress (done, in progress, blocked); Key decisions and why; " +
  "Next steps; Critical context (exact names, paths, numbers, IDs, commands); Files read and modified. " +
  "Respond with the summary text only. Do not call any tool.";

export const shouldCompact = (contextTokens: number, window: number, reserve = 16_384) => contextTokens > window - reserve;

// True while the last assistant turn still waits on tool results: never compact then.
export function inToolRound(messages: Message[]): boolean {
  const last = messages.at(-1)!;
  return last.role === "assistant" && Array.isArray(last.content) && last.content.some((b) => b?.type === "tool_use");
}

// `summarize(messages)` runs one model call on the history plus PROMPT.
export async function compact(messages: Message[], summarize: (m: Message[]) => Promise<string>): Promise<Message[]> {
  if (inToolRound(messages)) throw new Error("never compact mid tool round");
  const summary = await summarize([...messages, { role: "user", content: PROMPT }]);
  return [{
    role: "user",
    content: `<session-summary>\n${summary}\n</session-summary>\n\nContinue the task from where the summary leaves off.`,
  }];
}

import { strict as assert } from "node:assert";

if (import.meta.main) {
  assert.ok(shouldCompact(190_000, 200_000) && !shouldCompact(100_000, 200_000));
  const hist: Message[] = [
    { role: "user", content: "task" },
    { role: "assistant", content: [{ type: "tool_use", id: "1", name: "x", input: {} }] },
  ];
  await assert.rejects(compact(hist, async () => ""), /mid tool round/);
  hist.push({ role: "user", content: [{ type: "tool_result", tool_use_id: "1", content: "ok" }] });
  const seen: Message[][] = [];
  const out = await compact(hist, async (m) => (seen.push(m), "GOAL: ship"));
  assert.equal(out.length, 1);
  assert.match(out[0].content as string, /GOAL: ship/);
  assert.equal(seen[0].at(-1)!.content, PROMPT);
  console.log("compaction ok");
}
