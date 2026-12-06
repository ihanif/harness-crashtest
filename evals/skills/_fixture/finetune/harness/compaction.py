"""Simple compaction (BP-C1, BP-C9).

When the context is nearly full, the whole history is replaced by one summary message and
nothing else is replayed. Keeping the last few turns verbatim (Pi's shape) breaks Claude's
thinking-block binding, so this module does not do it.
"""
PROMPT = (
    "Summarise this session so a fresh run can continue it. Use these headings: Goal; "
    "Constraints and preferences; Progress (done, in progress, blocked); Key decisions and why; "
    "Next steps; Critical context (exact names, paths, numbers, IDs, commands); Files read and modified. "
    "Respond with the summary text only. Do not call any tool."
)


def should_compact(context_tokens: int, window: int, reserve: int = 16_384) -> bool:
    return context_tokens > window - reserve


def in_tool_round(messages) -> bool:
    """True while the last assistant turn still waits on tool results: never compact then."""
    last = messages[-1]
    return last["role"] == "assistant" and any(
        isinstance(b, dict) and b.get("type") == "tool_use" for b in last["content"]
    )


def compact(messages: list, summarize) -> list:
    """`summarize(messages) -> str` runs one model call on the history plus PROMPT."""
    if in_tool_round(messages):
        raise ValueError("never compact mid tool round")
    summary = summarize(messages + [{"role": "user", "content": PROMPT}])
    return [{
        "role": "user",
        "content": f"<session-summary>\n{summary}\n</session-summary>\n\nContinue the task from where the summary leaves off.",
    }]


if __name__ == "__main__":
    assert should_compact(190_000, 200_000) and not should_compact(100_000, 200_000)
    hist = [{"role": "user", "content": "task"}, {"role": "assistant", "content": [{"type": "tool_use", "id": "1", "name": "x", "input": {}}]}]
    assert in_tool_round(hist)
    try:
        compact(hist, lambda m: "")
        raise SystemExit("compact did not refuse")
    except ValueError as e:
        assert "mid tool round" in str(e)
    hist.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": "1", "content": "ok"}]})
    seen = []
    out = compact(hist, lambda m: seen.append(m) or "GOAL: ship")
    assert len(out) == 1 and "GOAL: ship" in out[0]["content"]
    assert seen[0][-1]["content"] == PROMPT
    print("compaction ok")
