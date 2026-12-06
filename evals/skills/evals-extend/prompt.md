---
description: harness-evals should fire and extend the suite so every Never item in HARNESS.md is covered.
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit]
---

This repo is a finetune agent harness; HARNESS.md is its spec and evals/ is its eval suite. The suite doesn't cover everything the spec promises. Extend it so every success criterion and every Never item has at least one case, and tell me which case covers which item. Don't run anything that calls a real model.
