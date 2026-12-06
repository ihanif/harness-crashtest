"""Hook bus (BP-H1..H4).

Events and payloads:
  session_start(task)                      return text to add to the first message
  pre_tool(name, args, tier)               raise Block to stop the call; mutate `args` to rewrite it
  post_tool(name, args, output, error)     return text the model sees after the tool results
  pre_compact(messages)                    raise Block to skip this compaction
  stop(text, messages)                     raise Block("why") to refuse to stop: "done means verified" (BP-H3)

A handler that crashes on a blocking event blocks (fail closed, BP-P6); elsewhere it is skipped.
"""
from collections import defaultdict

BLOCKING = {"pre_tool", "pre_compact", "stop"}
MAX_CONTEXT = 10_000  # per handler, so one noisy hook cannot flood the context (BP-H4)


class Block(Exception):
    pass


class Hooks:
    def __init__(self):
        self._handlers = defaultdict(list)

    def on(self, event):
        def register(fn):
            self._handlers[event].append(fn)
            return fn
        return register

    def emit(self, event, **payload) -> list[str]:
        context = []
        for fn in self._handlers[event]:
            try:
                out = fn(**payload)
            except Block:
                raise
            except Exception as e:
                if event in BLOCKING:
                    raise Block(f"hook {fn.__name__} failed: {e}") from e
                continue
            if isinstance(out, str) and out:
                context.append(out[:MAX_CONTEXT])
        return context


if __name__ == "__main__":
    h = Hooks()

    @h.on("pre_tool")
    def no_prod(name, args, tier):
        if "prod" in args.get("target", ""):
            raise Block("never touch prod")
        args["target"] = args["target"].strip()

    @h.on("post_tool")
    def remind(**_):
        return "x" * 20_000

    @h.on("stop")
    def broken(**_):
        raise ValueError("boom")

    args = {"target": " staging "}
    h.emit("pre_tool", name="deploy", args=args, tier="external")
    assert args["target"] == "staging"
    try:
        h.emit("pre_tool", name="deploy", args={"target": "prod"}, tier="external")
        raise AssertionError("should block")
    except Block as b:
        assert "prod" in str(b)
    assert len(h.emit("post_tool", name="x", args={}, output="", error=False)[0]) == MAX_CONTEXT
    try:
        h.emit("stop", text="", messages=[])
        raise AssertionError("crashed stop hook must block")
    except Block:
        pass
    print("hooks ok")
