// Budget guard (BP-R6): stop a run that passes its token, money or wall-time limit.
// Prices are per million tokens and passed in by you, because they change. Cache writes are
// billed at 1.25x input and cache reads at 0.1x.

export class BudgetExceeded extends Error {}

export type Usage = {
  input_tokens?: number | null;
  output_tokens?: number | null;
  cache_creation_input_tokens?: number | null;
  cache_read_input_tokens?: number | null;
};

export class Budget {
  tokens = 0;
  usd = 0;
  started = performance.now();
  maxTokens?: number;
  maxUsd?: number;
  maxSeconds?: number;
  usdPerMtokIn = 0;
  usdPerMtokOut = 0;

  constructor(opts: Partial<Pick<Budget, "maxTokens" | "maxUsd" | "maxSeconds" | "usdPerMtokIn" | "usdPerMtokOut" | "started">> = {}) {
    Object.assign(this, opts);
  }

  add(u: Usage) {
    const fresh = u.input_tokens ?? 0, written = u.cache_creation_input_tokens ?? 0;
    const read = u.cache_read_input_tokens ?? 0, out = u.output_tokens ?? 0;
    this.tokens += fresh + written + read + out;
    this.usd += ((fresh + 1.25 * written + 0.1 * read) * this.usdPerMtokIn + out * this.usdPerMtokOut) / 1e6;
  }

  check() {
    if (this.maxTokens != null && this.tokens > this.maxTokens) throw new BudgetExceeded(`tokens ${this.tokens} > ${this.maxTokens}`);
    if (this.maxUsd != null && this.usd > this.maxUsd) throw new BudgetExceeded(`cost $${this.usd.toFixed(2)} > $${this.maxUsd.toFixed(2)}`);
    if (this.maxSeconds != null && (performance.now() - this.started) / 1000 > this.maxSeconds)
      throw new BudgetExceeded(`wall time > ${this.maxSeconds}s`);
  }
}

import { strict as assert } from "node:assert";

if (import.meta.main) {
  const b = new Budget({ maxUsd: 1, usdPerMtokIn: 4, usdPerMtokOut: 20 });
  b.add({ input_tokens: 100_000, cache_read_input_tokens: 1_000_000, output_tokens: 10_000 });
  assert.ok(Math.abs(b.usd - 1.0) < 1e-9 && b.tokens === 1_110_000);
  b.check();
  b.add({ output_tokens: 1 });
  assert.throws(() => b.check(), BudgetExceeded);
  assert.throws(() => new Budget({ maxSeconds: 0, started: performance.now() - 1000 }).check(), BudgetExceeded);
  console.log("budget ok");
}
