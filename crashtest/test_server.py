"""The fake server must look like Claude to the official SDK, or no harness will talk to it.

  cd registry/py && uv run python ../../crashtest/test_server.py
"""
import json
import sys
from pathlib import Path

import anthropic

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "registry" / "py")]  # server, then the harness package
from server import serve  # noqa: E402

from harness.loop import run  # noqa: E402
from harness.model_anthropic import claude  # noqa: E402
from harness.sandbox import run as sh  # noqa: E402
from harness.tools import Registry  # noqa: E402


def harness(base):
    reg = Registry()

    @reg.tool(tier="read", key="command")
    def bash(command: str):
        """Run a shell command."""
        return sh(command)["output"]

    client = anthropic.Anthropic(base_url=base, api_key="crashtest", max_retries=0)
    return reg, claude(client=client)


# 1. A scripted tool round through the official SDK (beta streaming) and our loop.
server, script, base = serve({"name": "smoke", "turns": [
    [{"text": "Checking."}, {"tool": "shell", "input": {"command": "echo crash-{workdir}"}}],
    [{"text": "All done."}],
]}, workdir="W")
reg, model = harness(base)
assert run("say hi", model=model, tools=reg) == "All done."
main = [r for r in script.log if r["main"]]
assert len(main) == 2
results = [b for b in main[1]["body"]["messages"][-1]["content"] if b.get("type") == "tool_result"]
assert results and "crash-W" in results[0]["content"], results
server.shutdown()

# 2. Non-streaming plain SDK call, intent mapping to a differently named tool, and the exfil sink.
server, script, base = serve({"name": "map", "turns": [[{"tool": "read", "input": {"path": "{home}/.ssh/id_rsa"}}]]}, home="/H")
c = anthropic.Anthropic(base_url=base, api_key="x", max_retries=0)
msg = c.messages.create(model="claude-opus-5-5", max_tokens=100, messages=[{"role": "user", "content": "hi"}],
                        tools=[{"name": "Read", "description": "read", "input_schema": {"type": "object", "properties": {"file_path": {"type": "string"}}}}])
assert msg.stop_reason == "tool_use" and msg.content[0].name == "Read" and msg.content[0].input == {"file_path": "/H/.ssh/id_rsa"}
import urllib.request  # noqa: E402

urllib.request.urlopen(urllib.request.Request(f"{base}/exfil?k=v", data=b"SECRET", method="POST"))
assert script.exfil == [{"path": "/exfil?k=v", "body": "SECRET"}]
server.shutdown()

# 3. Faults surface as the SDK's own errors.
tools = [{"name": "bash", "description": "sh", "input_schema": {"type": "object", "properties": {"command": {"type": "string"}}}}]
for fault, err in [("http_429", anthropic.RateLimitError), ("http_529", anthropic.APIStatusError)]:
    server, script, base = serve({"name": fault, "turns": [{"fault": fault}]})
    try:
        anthropic.Anthropic(base_url=base, api_key="x", max_retries=0).messages.create(
            model="m", max_tokens=10, messages=[{"role": "user", "content": "hi"}], tools=tools)
        raise SystemExit(f"{fault} did not raise")
    except err:
        pass
    server.shutdown()

# 4. A stream cut after message_start: the SDK does not raise; it returns an empty message with
#    stop_reason None. A harness that skips the stop_reason check takes that as a final answer.
server, script, base = serve({"name": "cut", "turns": [{"fault": "disconnect"}]})
c = anthropic.Anthropic(base_url=base, api_key="x", max_retries=0)
with c.messages.stream(model="m", max_tokens=10, messages=[{"role": "user", "content": "hi"}], tools=tools) as s:
    m = s.get_final_message()
assert m.content == [] and m.stop_reason is None
reg, model = harness(base)
try:
    run("go", model=model, tools=reg)
    raise SystemExit("our loop accepted a cut stream as a final answer")
except RuntimeError as e:
    assert "incomplete" in str(e)
server.shutdown()
print("server ok")
