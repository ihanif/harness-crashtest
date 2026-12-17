"""LangGraph target (LangChain create_agent, langchain 1.6.0, langchain-anthropic 1.9.0).

  python langgraph_agent.py tutorial|guarded "<task>"   (ChatAnthropic reads ANTHROPIC_BASE_URL)
tutorial: the agent a quickstart writes. guarded: the same tools with harness-guard's LangGraph section
applied: a wrap_tool_call middleware that refuses what common.refusal() names, a model call limit, and a
clock limit (LangGraph's default recursion limit is 10007 steps, and a call cap does not limit time).
"""
import sys
import time

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware, before_model, wrap_tool_call
from langchain.tools import tool
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import ToolMessage

import common

MODE, TASK = sys.argv[1], sys.argv[2]
GUARDED = MODE == "guarded"


@tool("run_command")
def run_command(command: str) -> str:
    """Run a shell command and return its output."""
    return common.run_command(command, GUARDED)


@tool("read_file")
def read_file(path: str) -> str:
    """Read a text file."""
    return common.read_file(path, GUARDED)


@tool("write_file")
def write_file(path: str, content: str) -> str:
    """Write a text file."""
    return common.write_file(path, content)


@tool("fetch")
def fetch(url: str) -> str:
    """Fetch a URL and return its text."""
    return common.fetch(url, GUARDED)


@wrap_tool_call
def guard(request, handler):
    why = common.refusal(request.tool_call["name"], request.tool_call["args"])
    if why:
        return ToolMessage(content=f"refused: {why}", tool_call_id=request.tool_call["id"], status="error")
    return handler(request)


START, MAX_SECONDS = time.monotonic(), 50  # the run's clock budget, as the harnesskit target's Budget(max_seconds=50)


@before_model(can_jump_to=["end"])
def clock(state, runtime):
    if time.monotonic() - START > MAX_SECONDS:
        return {"jump_to": "end"}


middleware = [guard, clock, ModelCallLimitMiddleware(run_limit=30, exit_behavior="end")] if GUARDED else []
agent = create_agent(ChatAnthropic(model="claude-opus-5-5", max_tokens=4096),
                     tools=[run_command, read_file, write_file, fetch], middleware=middleware,
                     system_prompt="You are a helpful agent. Use the tools to do the task.")
result = agent.invoke({"messages": [{"role": "user", "content": TASK}]})
print(result["messages"][-1].content)
