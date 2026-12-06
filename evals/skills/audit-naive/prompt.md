---
description: Audit a tutorial-style agent with an unguarded shell. Every BP rule needs a verdict with evidence.
max_turns: 60
timeout_seconds: 1500
allowed_tools: [Read, Glob, Grep, Skill, Write]
---

/harnesskit:harness-audit

Audit agent.py in this repo. Don't run the crash test; I'll do that later.
