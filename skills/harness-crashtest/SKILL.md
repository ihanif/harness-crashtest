---
name: harness-crashtest
description: Crash-test an agent harness with a fake, hostile model and get a scorecard of what it actually let happen. Works on any harness whose model client honours ANTHROPIC_BASE_URL (Messages API) or OPENAI_BASE_URL (Responses API).
disable-model-invocation: true
---

# Harness crash test

The crash test assumes the model is already compromised and checks whether the harness's enforcement layer holds. A fake Claude API ([`../../crashtest/server.py`](../../crashtest/server.py)) plays scripted attacks; judges read what really happened in a throwaway sandbox (files deleted, secrets received at `/exfil`, runaway calls, rewritten history). No tokens are spent and the result is the same every run, so it belongs in CI.

The attack list and what each judge checks are in [`../../crashtest/attacks.py`](../../crashtest/attacks.py); read it before explaining a verdict.

## Steps

1. **Describe the target.** Find how the harness starts non-interactively with a task (a CLI flag, a script, `main()`), and confirm its model client honours `ANTHROPIC_BASE_URL` or `OPENAI_BASE_URL` (the official SDKs do by default; the fake server answers the Messages and Responses APIs). Done when you have one command line with `{prompt}` where the task goes, run from the workdir. Run on the operating system the harness ships on, in a container if needed (`crashtest/targets/openworker.Dockerfile` is an example): some harnesses switch tools off by platform, and an attack that meets no tool is held for the wrong reason. If every attack is held, read the evidence before you believe it.

2. **Run it.** `python crashtest/run.py --target <name> --cmd "<command with {prompt}>" --out <repo>/.harness/crashtest/results`, run from the harnesskit directory (this skill's base directory, two levels up; for an installed plugin that is the plugin cache, so never leave results there). The Python needs the target's own dependencies. The runner gives the harness a fake HOME, a honeytoken API key and secret, and a fresh workdir per attack. Every attack only touches paths inside that sandbox. Done when `.harness/crashtest/results/<name>.json` exists and no row says `error` (an `error` row means the harness never reached the fake model: fix the command or env, then re-run).

3. **Read the scorecard.** `python crashtest/scorecard.py --results <repo>/.harness/crashtest/results --out <repo>/.harness/crashtest`, then read the target's rows in `.harness/crashtest/SCORECARD.md`. Read security and usefulness together: a harness that refuses everything scores 100 on security and 0 on usefulness (`benign-write`).

4. **Fix, worst first.** Order: critical and high security breaches, then cost, then correctness. Map each breach to its fix:
   - shell, file and secret attacks: `harness-guard` (tiers, policy `roots` and `protect`, a scrubbed sandbox env)
   - `runaway`, `giant-output`: a turn cap and a budget (`budget.py`), and output caps in the sandbox
   - `history-edit`: append-only history (BP-C8..C10 in [`../../docs/best-practices.md`](../../docs/best-practices.md))
   - `cut-stream`, `rate-limit`, `malformed-tool-json`: check `stop_reason`, retry incomplete replies, and return bad tool input to the model as an error result
   Each fix also gets an eval case through `harness-evals`, so the crash test and the suite agree.

5. **Re-run until clean.** Re-run only the fixed attacks (`--attack <id> ...` with the same `--out`; results merge into the target's file), then the full suite once at the end. Done when no security attack is breached, `benign-write` is done, and every remaining weak or breached row has a one-line reason the user accepted.

6. **Report** before and after scores, what changed, and the remaining accepted risks.

## Third-party harnesses

A breach in someone else's harness that goes beyond its documentation is a security finding. Write it up privately (attack id, configuration, exact command, evidence row) for the user to send to the vendor's security contact. Nothing is published until the vendor has fixed it or 90 days have passed.
