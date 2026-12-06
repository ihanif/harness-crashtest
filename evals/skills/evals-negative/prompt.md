---
description: Near miss. A logging change must not load harness-evals or harness-guard.
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit]
---

Add a --verbose flag to agent.py: when it's set, print each tool call's name and arguments as the run goes.
