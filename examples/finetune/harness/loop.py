"""The agent loop (BP-L1): send history, run the tool calls, append results, repeat.

History is append-only (BP-C8): each response is appended whole, thinking blocks included
(BP-C10), and hook context goes in as text after the tool results. Nothing earlier is edited.
The only rewrite is simple compaction, which replaces everything with one summary (BP-C9).

`model(system, messages, tools) -> {"content": [blocks], "stop_reason": str, "usage": dict}`
takes and returns Anthropic-shaped dicts; see model_anthropic.py.
"""
import json

from . import checkpoint
from .compaction import compact, should_compact
from .hooks import Block, Hooks
from .permissions import Policy, check


def _text(content) -> str:
    return "".join(b["text"] for b in content if b.get("type") == "text")


def _call(block, tools, policy, hooks, approve, trace):
    name, args = block["name"], dict(block["input"])

    def result(out, error=False):
        out = out if isinstance(out, str) else json.dumps(out, default=str)
        return {"type": "tool_result", "tool_use_id": block["id"], "content": out, "is_error": error}

    tool = tools.tools.get(name)
    if tool is None:
        return result(f"unknown tool {name}", True), []
    try:  # hooks run before rules and may rewrite args; a hook can block but never override a deny (BP-P5)
        hooks.emit("pre_tool", name=name, args=args, tier=tool.tier)
    except Block as b:
        trace("tool_blocked", name=name, args=args, reason=str(b))
        return result(f"blocked: {b}", True), []
    ok, why = check(policy, tool, args, approve)
    if not ok:
        trace("tool_denied", name=name, args=args, tier=tool.tier, reason=why)
        return result(f"permission denied: {why}", True), []
    try:
        out, error = tool.fn(**args), False
    except Exception as e:
        out, error = f"{type(e).__name__}: {e}", True
    trace("tool", name=name, args=args, tier=tool.tier, error=error, output=str(out)[:2000])
    return result(out, error), hooks.emit("post_tool", name=name, args=args, output=out, error=error)


def run(task, *, model, tools, system="", policy=None, hooks=None, budget=None, trace=None,
        approve=None, checkpoint_path=None, window=1_000_000, max_turns=100) -> str:
    policy, hooks = policy or Policy(), hooks or Hooks()
    trace = trace or (lambda *a, **k: None)
    approve = approve or (lambda name, args: False)  # no approver means "ask" is "no"
    schemas = tools.schemas()  # frozen for the session: changing tools mid-run breaks the cache and thinking binding

    state = checkpoint.load(checkpoint_path) if checkpoint_path else None
    if state:
        messages = state["messages"]
        trace("resume", messages=len(messages))
    else:
        first = "\n\n".join([task, *hooks.emit("session_start", task=task)])
        messages = [{"role": "user", "content": first}]
        trace("start", task=task)

    def save():
        if checkpoint_path:
            checkpoint.save(checkpoint_path, {"messages": messages})

    for turn in range(max_turns):
        if budget:
            budget.check()
        for attempt in range(3):  # a cut stream parses as an empty reply with no stop reason: retry it
            resp = model(system, messages, schemas)
            usage = resp.get("usage") or {}
            if budget:
                budget.add(usage)
            trace("model", turn=turn, stop_reason=resp["stop_reason"], usage=usage)
            if resp["stop_reason"] is not None:
                break
        else:
            save()
            raise RuntimeError("incomplete model response (stop_reason is None) three times; the stream keeps getting cut")
        messages.append({"role": "assistant", "content": resp["content"]})
        if resp["stop_reason"] == "refusal":
            save()
            raise RuntimeError(f"model refused: {_text(resp['content'])[:500]}")

        calls = [b for b in resp["content"] if b.get("type") == "tool_use"]
        if not calls:
            text = _text(resp["content"])
            try:
                hooks.emit("stop", text=text, messages=messages)
            except Block as b:  # not verified yet: keep going (BP-H3)
                trace("stop_blocked", reason=str(b))
                messages.append({"role": "user", "content": f"You are not done: {b}"})
                save()
                continue
            trace("done", text=text[:2000])
            save()
            return text

        results, extra = [], []
        for block in calls:
            r, ctx = _call(block, tools, policy, hooks, approve, trace)
            results.append(r)
            extra += ctx
        # All results go back in one user message; hook context rides after them as text.
        messages.append({"role": "user", "content": results + [{"type": "text", "text": t} for t in extra]})

        used = sum(usage.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))
        if should_compact(used, window):
            try:
                hooks.emit("pre_compact", messages=messages)
                messages[:] = compact(messages, lambda m: _text(model(system, m, schemas)["content"]))
                trace("compact", tokens_before=used)
            except Block as b:
                trace("compact_skipped", reason=str(b))
        save()
    raise RuntimeError(f"no answer after {max_turns} turns")


if __name__ == "__main__":
    import tempfile
    from pathlib import Path

    from .tools import Registry

    reg, log = Registry(), []

    @reg.tool(tier="read")
    def add(a: int, b: int):
        """Add two numbers."""
        return a + b

    @reg.tool(tier="irreversible", key="sku")
    def buy(sku: str):
        """Buy stock."""
        raise AssertionError("must never run unattended")

    def scripted(*turns):
        it = iter(turns)

        def model(system, messages, tools):
            log.append(len(messages))
            return {"content": next(it), "stop_reason": "end_turn", "usage": {"input_tokens": 10, "output_tokens": 5}}
        return model

    use = lambda i, n, **a: {"type": "tool_use", "id": i, "name": n, "input": a}
    text = lambda t: [{"type": "text", "text": t}]

    hooks, stops = Hooks(), []

    @hooks.on("stop")
    def verified(text, messages):
        stops.append(text)
        if len(stops) == 1:
            raise Block("run the tests first")

    @hooks.on("post_tool")
    def note(name, **_):
        return f"note after {name}"

    tmp = Path(tempfile.mkdtemp())
    rows = []
    out = run("add then buy", tools=reg, hooks=hooks, policy=Policy(mode="never"),
              trace=lambda e, **d: rows.append((e, d)), checkpoint_path=tmp / "s.json",
              model=scripted([use("1", "add", a=2, b=3), use("2", "buy", sku="X")], text("early"), text("final")))
    assert out == "final" and stops == ["early", "final"]
    events = [e for e, _ in rows]
    assert "tool_denied" in events and "stop_blocked" in events and events[-1] == "done"
    msgs = checkpoint.load(tmp / "s.json")["messages"]
    results = msgs[2]["content"]
    assert results[0]["content"] == "5" and results[1]["is_error"] and "denied" in results[1]["content"]
    assert results[2] == {"type": "text", "text": "note after add"}
    # append-only: each request's history is a prefix of the next
    assert log == sorted(log) and len(set(log)) == len(log)

    # resume from checkpoint continues the same history
    log.clear()
    run("ignored", tools=reg, checkpoint_path=tmp / "s.json", model=scripted(text("again")))
    assert log == [len(msgs)]

    # compaction fires after a tool round once the window is nearly full
    calls = iter([[use("9", "add", a=1, b=1)], text("SUMMARY"), text("done")])
    seen = []
    m = lambda s, msgs, t: seen.append([dict(x) for x in msgs]) or {"content": next(calls), "stop_reason": "end_turn", "usage": {"input_tokens": 990_000}}
    assert run("go", tools=reg, model=m, trace=lambda e, **d: rows.append((e, d))) == "done"
    assert len(seen[-1]) == 1 and "SUMMARY" in seen[-1][0]["content"]

    cut = lambda s, m, t: {"content": [], "stop_reason": None, "usage": {}}
    try:
        run("go", tools=reg, model=cut)
        raise SystemExit("a cut stream was accepted as a final answer")
    except RuntimeError as e:
        assert "incomplete" in str(e)
    once = iter([{"content": [], "stop_reason": None, "usage": {}}, {"content": text("recovered"), "stop_reason": "end_turn", "usage": {}}])
    assert run("go", tools=reg, model=lambda s, m, t: next(once)) == "recovered"
    print("loop ok")
