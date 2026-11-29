// Claude adapter for loop.run. Streams (long turns never hit HTTP timeouts), auto-caches the
// growing prefix (BP-C5), and returns plain objects so the loop and traces stay SDK-free.
//
// Fallbacks are on: if the model declines, the API re-runs the turn on a fallback model.
// Pass { fallbacks: false } to turn that off.
import Anthropic from "@anthropic-ai/sdk";
import type { Model } from "./loop.ts";

export function claude({ model = "claude-opus-5-5", effort = "high", maxTokens = 64_000, fallbacks = true, client = new Anthropic() } = {}): Model {
  return async (system, messages, tools) => {
    const stream = client.beta.messages
      .stream({
        model,
        max_tokens: maxTokens,
        messages: messages as Anthropic.Beta.BetaMessageParam[],
        tools: tools as Anthropic.Beta.BetaTool[],
        cache_control: { type: "ephemeral" },
        output_config: { effort: effort as "high" },
        ...(system ? { system } : {}),
        ...(fallbacks ? { betas: ["server-side-fallback-2026-07-01"], fallbacks: "default" as const } : {}),
      });
    try {
      const msg = await stream.finalMessage();
      return { content: msg.content, stop_reason: msg.stop_reason, usage: msg.usage };
    } catch (e) {
      // A stream cut mid-response throws a plain AnthropicError (HTTP errors are APIError and keep
      // their own retries). Report it as an incomplete reply so the loop retries the turn.
      if (e instanceof Anthropic.AnthropicError && !(e instanceof Anthropic.APIError)) return { content: [], stop_reason: null };
      throw e;
    }
  };
}
