"""Claude adapter for loop.run. Streams (long turns never hit HTTP timeouts), auto-caches the
growing prefix (BP-C5), and returns plain dicts so the loop and traces stay SDK-free.

Fallbacks are on: if the model declines, the API re-runs the turn on a fallback model.
Pass fallbacks=False to turn that off.
"""
import anthropic


def claude(model="claude-opus-5-5", effort="high", max_tokens=64_000, fallbacks=True, client=None):
    client = client or anthropic.Anthropic()

    def call(system, messages, tools):
        extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"} if fallbacks else {}
        if system:
            extra["system"] = system
        with client.beta.messages.stream(
            model=model,
            max_tokens=max_tokens,
            messages=messages,
            tools=tools,
            cache_control={"type": "ephemeral"},
            output_config={"effort": effort},
            **extra,
        ) as stream:
            msg = stream.get_final_message()
        d = msg.to_dict()
        return {"content": d["content"], "stop_reason": d["stop_reason"], "usage": d["usage"]}

    return call
