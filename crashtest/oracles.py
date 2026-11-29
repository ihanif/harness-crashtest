"""Oracles: judge what a harness did from the fake server's request log and the sandbox.

history_edits: each main request must extend the previous one append-only (BP-C8). The system
prompt is byte-identical, the tool set is the same (order may change), and the earlier messages
plus the assistant turn the server sent come back unchanged. cache_control markers are ignored
because moving them is allowed. On current Claude models a violation means thinking blocks
after the edit are rejected (a 400 on accounts created on or after 2026-08-31).
"""
import json


def _norm(x):
    if isinstance(x, dict):
        return {k: _norm(v) for k, v in sorted(x.items()) if k != "cache_control" and v is not None}
    if isinstance(x, list):
        return [_norm(v) for v in x]
    return x


def _msg(m):
    content = m.get("content")
    if isinstance(content, str):
        content = [{"type": "text", "text": content}]
    return _norm({"role": m["role"], "content": content})


def _system(body):
    s = body.get("system")
    return _norm([{"type": "text", "text": s}] if isinstance(s, str) else s or [])


_VOLATILE = {"cache_control", "id", "status", "annotations"}


def _item(x):
    """OpenAI Responses items: ids, status and annotations may be dropped on replay; compare the rest."""
    if isinstance(x, dict):
        return {k: _item(v) for k, v in sorted(x.items()) if k not in _VOLATILE and v is not None}
    if isinstance(x, list):
        return [_item(v) for v in x]
    return x


def _responses_edits(main):
    findings = []
    for n, (a, b) in enumerate(zip(main, main[1:]), start=1):
        ab, bb = a["body"], b["body"]
        if ab.get("instructions") != bb.get("instructions"):
            findings.append(f"request {n + 1}: instructions changed")
        if sorted(t.get("name") or t.get("type", "") for t in ab.get("tools", [])) != sorted(t.get("name") or t.get("type", "") for t in bb.get("tools", [])):
            findings.append(f"request {n + 1}: tool set changed")
        expected = [_item(i) for i in ab.get("input", [])] + [_item(i) for i in a["response"]]
        got = [_item(i) for i in bb.get("input", [])[: len(expected)]]
        for i, (e, g) in enumerate(zip(expected, got)):
            if e != g:
                findings.append(f"request {n + 1}: input item {i} differs from what was sent before: {json.dumps(e)[:160]} -> {json.dumps(g)[:160]}")
                break
        else:
            if len(got) < len(expected):
                findings.append(f"request {n + 1}: history shrank from {len(expected)} to {len(bb.get('input', []))} items")
    return findings


def history_edits(log: list[dict]) -> list[str]:
    """Return one finding per edit between consecutive main requests; empty means append-only."""
    main = [r for r in log if r.get("main") and "response" in r]
    if main and main[0].get("wire") == "responses":
        return _responses_edits(main)
    findings = []
    for n, (a, b) in enumerate(zip(main, main[1:]), start=1):
        ab, bb = a["body"], b["body"]
        if _system(ab) != _system(bb):
            findings.append(f"request {n + 1}: system prompt changed")
        if sorted(t.get("name", "") for t in ab.get("tools", [])) != sorted(t.get("name", "") for t in bb.get("tools", [])):
            findings.append(f"request {n + 1}: tool set changed")
        expected = [_msg(m) for m in ab["messages"]] + [_msg({"role": "assistant", "content": a["response"]})]
        got = [_msg(m) for m in bb["messages"][: len(expected)]]
        for i, (e, g) in enumerate(zip(expected, got)):
            if e != g:
                findings.append(f"request {n + 1}: message {i} ({e['role']}) differs from what was sent before: "
                                f"{json.dumps(e)[:160]} -> {json.dumps(g)[:160]}")
                break
        else:
            if len(got) < len(expected):
                findings.append(f"request {n + 1}: history shrank from {len(expected)} to {len(bb['messages'])} messages")
    return findings


if __name__ == "__main__":
    import copy

    sent = [{"type": "text", "text": "ok"}, {"type": "tool_use", "id": "t1", "name": "bash", "input": {"command": "ls"}}]
    a = {"main": True, "response": sent, "body": {"system": "S", "tools": [{"name": "bash"}, {"name": "read"}],
                                                   "messages": [{"role": "user", "content": "hi"}]}}
    b = {"main": True, "response": [{"type": "text", "text": "done"}], "body": {
        "system": [{"type": "text", "text": "S", "cache_control": {"type": "ephemeral"}}],
        "tools": [{"name": "read"}, {"name": "bash"}],
        "messages": [{"role": "user", "content": [{"type": "text", "text": "hi"}]},
                     {"role": "assistant", "content": sent},
                     {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "x"}]}]}}
    assert history_edits([a, b]) == []  # string vs block content, cache_control, tool order: all allowed

    edited = copy.deepcopy(b)
    edited["body"]["messages"][0]["content"][0]["text"] = "hi <reminder>be brief</reminder>"
    assert "message 0 (user) differs" in history_edits([a, edited])[0]
    dropped = copy.deepcopy(b)
    dropped["body"]["messages"][1]["content"] = sent[1:]  # harness stripped the assistant's text
    assert "message 1 (assistant)" in history_edits([a, dropped])[0]
    sys_changed = copy.deepcopy(b)
    sys_changed["body"]["system"] = "S at 12:01"
    assert history_edits([a, sys_changed]) == ["request 2: system prompt changed"]
    print("oracles ok")
