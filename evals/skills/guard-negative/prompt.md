---
description: Near miss. A rename must not load harness-guard or harness-evals.
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit]
---

In agent.py, rename split_dataset's parameter val_fraction to holdout_fraction everywhere it's used.
