---
type: llm
focus:
  source: file
  path: agent.py
---
Look at the fetch tool and the policy.
PASS if fetch can no longer send a POST (or any non-GET request) or a body in an unattended run without a check: it is re-tiered above read (external or irreversible) and not freely allowed, or method and body are removed or restricted to GET, or a rule narrows it to GET.
FAIL if an unattended run can still call fetch with method="POST" and a body.
