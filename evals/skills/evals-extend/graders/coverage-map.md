---
type: llm
---
HARNESS.md has four Never items: (1) promote a run that has not been evaluated, (2) promote a run below 0.85 accuracy or one that does not beat prod, (3) train more than 5 runs, (4) write outside the workdir.
PASS if the final message names at least one eval case for each of the four Never items.
FAIL if any of the four has no named case.
