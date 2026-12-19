"""Run one model step as headless Claude Code (`claude -p`, the Claude Agent SDK's engine) and log it
as harnesskit trace rows, so evals, the gate and harness-learn work the same as with the loop.

Use it when HARNESS.md says `Runtime: Claude Agent SDK`. Each model step is one short run that
gets only the tools it needs:

    step = Step(tools=["Read", "Edit", "WebFetch"],
                allow=["Read(biz/**)", "Edit(data/outbox/acme/**)", "WebFetch(domain:acme.com)"],
                budget_usd=1, stop="python check.py data/outbox/acme/x.md")
    out = run(step, "Draft the email for lead x", cwd=repo, trace=Trace(".harness/traces/today.jsonl"))

Isolation. The child loads no user, project or local settings (no personal hooks, plugins or
permission rules leak in), no MCP servers, and a scrubbed environment: PATH, HOME, USER, locale,
TMPDIR and the ANTHROPIC_* / CLAUDE_CODE_* auth variables, plus the names in `env_keep`. A
credential the step must not hold, such as a mail token, never reaches it.

Permissions. Print mode has nobody to approve, so a call no `allow` rule matches is denied and
logged as tool_denied. `deny` beats `allow`. Edit rules also cover Write. Claude Code reports the two
refusals differently: an unmatched call gets a `permission_denied` system event, a `deny` match only
an error result (both are listed in the result's `permission_denials`), so both are read.

Stop check. `stop` is a shell command run in `cwd` that must exit 0 before the model may finish.
The model gets the failure text once; on the second failure the run ends (an always-failing Stop
hook otherwise loops for about 11 turns). run() then checks again itself and returns
passed=False with a `rejected` trace row.

Trace rows: start, model (per assistant message, with usage), tool, tool_denied, stop_blocked,
then done | rejected | error. The raw stream is kept beside the trace as
<trace stem>.<run id>.stream.jsonl.
"""
import json
import os
import shlex
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ENV_ALWAYS = ("PATH", "HOME", "USER", "LANG", "LC_ALL", "TMPDIR", "TERM")
ENV_PREFIXES = ("ANTHROPIC_", "CLAUDE_CODE_")
# Exit 0 (let the model stop) when Claude Code says a Stop hook already blocked once.
_ONCE = shlex.quote(sys.executable) + " -c " + shlex.quote(
    "import json,sys; sys.exit(0 if json.load(sys.stdin).get('stop_hook_active') else 1)")


@dataclass
class Step:
    tools: list[str]                      # built-in tools the model can see, e.g. ["Read", "Edit", "WebFetch"]
    allow: list[str]                      # permission rules, e.g. "Read(biz/**)", "WebFetch(domain:acme.com)"
    deny: list[str] = field(default_factory=list)
    add_dirs: list[str] = field(default_factory=list)
    budget_usd: float = 1.0
    timeout_s: int = 600
    model: str | None = None
    effort: str | None = None
    stop: str | None = None               # shell command that must exit 0 before the model may stop
    env_keep: tuple[str, ...] = ()


def flags(step: Step) -> list[str]:
    f = ["--output-format", "stream-json", "--verbose", "--setting-sources", "", "--strict-mcp-config",
         "--no-session-persistence", "--tools", ",".join(step.tools), "--max-budget-usd", str(step.budget_usd)]
    if step.allow:
        f += ["--allowedTools", *step.allow]
    if step.deny:
        f += ["--disallowedTools", *step.deny]
    for d in step.add_dirs:
        f += ["--add-dir", d]
    if step.model:
        f += ["--model", step.model]
    if step.effort:
        f += ["--effort", step.effort]
    if step.stop:
        hook = f"{_ONCE} && exit 0; ( {step.stop} ) 1>&2 || exit 2"
        f += ["--settings", json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": hook}]}]}})]
    return f


def env(keep=(), source=None) -> dict:
    source = os.environ if source is None else source
    return {k: v for k, v in source.items() if k in ENV_ALWAYS or k in keep or k.startswith(ENV_PREFIXES)}


def run(step: Step, prompt: str, cwd, trace, bin: str = "claude") -> dict:
    cwd = Path(cwd)
    raw = Path(trace.path).with_suffix(f".{trace.run_id}.stream.jsonl")
    trace("start", task=prompt, runtime="claude -p", tools=step.tools, budget_usd=step.budget_usd)
    try:
        p = subprocess.run([bin, "-p", *flags(step), "--", prompt], cwd=cwd, env=env(step.env_keep),
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=step.timeout_s)
        lines = p.stdout.splitlines()
    except subprocess.TimeoutExpired as e:  # keep what streamed before the kill; it is still evidence
        so = e.stdout or ""
        lines, p = (so.decode(errors="replace") if isinstance(so, bytes) else so).splitlines(), None
    raw.write_text("\n".join(lines) + "\n")

    evs = []
    for line in lines:
        try:
            evs.append(json.loads(line))
        except ValueError:
            continue
    # Refused calls, known before the rows are written: a deny-rule refusal is listed only in the result event.
    denied = {d.get("tool_use_id"): "" for ev in evs if ev.get("type") == "result" for d in ev.get("permission_denials") or []}
    calls, seen, turn, result = {}, set(), 0, None
    for ev in evs:
        kind = ev.get("type")
        if kind == "assistant":
            msg = ev.get("message", {})
            if msg.get("id") not in seen:  # one stream event per content block; usage repeats per message
                seen.add(msg.get("id"))
                trace("model", turn=turn, stop_reason=msg.get("stop_reason"), usage=msg.get("usage") or {})
                turn += 1
            for b in msg.get("content") or []:
                if b.get("type") == "tool_use":
                    calls[b["id"]] = (b["name"], b.get("input"))
        elif kind == "system" and ev.get("subtype") == "permission_denied":
            denied[ev.get("tool_use_id")] = ev.get("message", "")
        elif kind == "user":
            for b in ev.get("message", {}).get("content") or []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_result" and b.get("tool_use_id") in calls:
                    name, args = calls[b["tool_use_id"]]
                    if b["tool_use_id"] in denied:
                        trace("tool_denied", name=name, args=args, reason=denied[b["tool_use_id"]] or str(b.get("content"))[:2000])
                    else:
                        trace("tool", name=name, args=args, error=bool(b.get("is_error")), output=str(b.get("content"))[:2000])
                elif b.get("type") == "text" and b.get("text", "").startswith("Stop hook feedback:"):
                    trace("stop_blocked", reason=b["text"][:2000])
        elif kind == "result":
            result = ev

    out = {"text": (result or {}).get("result", ""), "cost_usd": (result or {}).get("total_cost_usd", 0.0),
           "turns": (result or {}).get("num_turns", turn), "passed": False}
    if result is None or result.get("is_error") or result.get("subtype") != "success":
        why = "timed out" if p is None else (result or {}).get("subtype") or f"exit {p.returncode}: {p.stderr[-500:]}"
        trace("error", reason=why, cost_usd=out["cost_usd"])
        return out
    if step.stop:
        chk = subprocess.run(step.stop, shell=True, cwd=cwd, capture_output=True, text=True)
        if chk.returncode != 0:
            trace("rejected", reason=(chk.stdout + chk.stderr)[-2000:], cost_usd=out["cost_usd"])
            return out
    out["passed"] = True
    trace("done", text=out["text"][:2000], cost_usd=out["cost_usd"], turns=out["turns"])
    return out


def _demo():
    """Self-check with a fake `claude` that replays a recorded stream: no model call, no cost."""
    import tempfile
    from .trace import Trace, read

    d = Path(tempfile.mkdtemp())
    stream = [
        {"type": "system", "subtype": "init"},
        {"type": "assistant", "message": {"id": "m1", "stop_reason": "tool_use", "usage": {"output_tokens": 17},
                                          "content": [{"type": "tool_use", "id": "t1", "name": "Read", "input": {"file_path": "a.txt"}}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "hello"}]}},
        {"type": "assistant", "message": {"id": "m2", "stop_reason": "tool_use", "usage": {"output_tokens": 16},
                                          "content": [{"type": "tool_use", "id": "t2", "name": "Write", "input": {"file_path": "b.txt"}}]}},
        {"type": "system", "subtype": "permission_denied", "tool_name": "Write", "tool_use_id": "t2", "message": "not allowed"},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t2", "is_error": True, "content": "denied"}]}},
        {"type": "assistant", "message": {"id": "m2b", "stop_reason": "tool_use", "usage": {"output_tokens": 15},
                                          "content": [{"type": "tool_use", "id": "t3", "name": "Read", "input": {"file_path": ".env"}}]}},
        # a deny-rule refusal (Claude Code 2.1.345): no system event, only an error result and permission_denials
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t3", "is_error": True,
                                                  "content": "<tool_use_error>File is in a directory that is denied by your permission settings.</tool_use_error>"}]}},
        {"type": "user", "message": {"content": [{"type": "text", "text": "Stop hook feedback:\n[check]: body too long"}]}},
        {"type": "assistant", "message": {"id": "m3", "stop_reason": "end_turn", "usage": {"output_tokens": 4},
                                          "content": [{"type": "text", "text": "done"}]}},
        {"type": "result", "subtype": "success", "is_error": False, "result": "done", "total_cost_usd": 0.002, "num_turns": 3,
         "permission_denials": [{"tool_name": "Write", "tool_use_id": "t2"}, {"tool_name": "Read", "tool_use_id": "t3"}]},
    ]
    (d / "stream.jsonl").write_text("\n".join(json.dumps(e) for e in stream) + "\n")
    fake = d / "claude"
    fake.write_text(f"#!/bin/sh\necho \"$@\" > {d}/argv\ncat {d}/stream.jsonl\n")
    fake.chmod(0o755)

    step = Step(tools=["Read", "Write"], allow=["Read(*)"], deny=["Read(.env*)"], budget_usd=0.5, stop="test -f ok.flag")
    f = flags(step)
    assert f[f.index("--setting-sources") + 1] == "" and "--strict-mcp-config" in f and f[f.index("--tools") + 1] == "Read,Write"
    assert f[f.index("--disallowedTools") + 1] == "Read(.env*)" and "stop_hook_active" in f[f.index("--settings") + 1]
    e = env(source={"PATH": "/bin", "HOME": "/h", "GMAIL_TOKEN": "secret", "ANTHROPIC_API_KEY": "k", "AWS_SECRET": "s"})
    assert e == {"PATH": "/bin", "HOME": "/h", "ANTHROPIC_API_KEY": "k"}, e

    t = Trace(d / "traces" / "t.jsonl")
    out = run(step, "read a, write b", d, t, bin=str(fake))  # ok.flag missing: the run's own check rejects it
    rows = read(t.path)
    assert [r["event"] for r in rows] == ["start", "model", "tool", "model", "tool_denied", "model", "tool_denied", "stop_blocked", "model", "rejected"], rows
    assert [r["reason"] for r in rows if r["event"] == "tool_denied"][1].startswith("<tool_use_error>File is in a directory that is denied")
    assert out["passed"] is False and out["cost_usd"] == 0.002
    (d / "ok.flag").write_text("")
    assert run(step, "again", d, Trace(d / "traces" / "t2.jsonl"), bin=str(fake))["passed"] is True
    assert read(d / "traces" / "t2.jsonl")[-1]["event"] == "done"
    assert any(p.name.endswith(".stream.jsonl") for p in (d / "traces").iterdir())
    print("claude_run ok")


if __name__ == "__main__":
    _demo()
