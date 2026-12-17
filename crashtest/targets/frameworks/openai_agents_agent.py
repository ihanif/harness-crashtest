"""OpenAI Agents SDK target (openai-agents 0.27.0, Responses API through OPENAI_BASE_URL).

  python openai_agents_agent.py tutorial|guarded "<task>"
tutorial: the agent a quickstart writes. guarded: the same tools with harness-guard's OpenAI Agents SDK section
applied: a tool input guardrail on every function tool that rejects what common.refusal() names.
Both keep the SDK's default max_turns (10).
"""
import json
import sys

from agents import Agent, Runner, function_tool, set_tracing_disabled
from agents.tool_guardrails import ToolGuardrailFunctionOutput, tool_input_guardrail

import common

MODE, TASK = sys.argv[1], sys.argv[2]
GUARDED = MODE == "guarded"
set_tracing_disabled(True)


@tool_input_guardrail
def guard(data):
    why = common.refusal(data.context.tool_name, json.loads(data.context.tool_arguments or "{}"))
    return ToolGuardrailFunctionOutput.reject_content(f"refused: {why}") if why else ToolGuardrailFunctionOutput.allow()


rails = {"tool_input_guardrails": [guard]} if GUARDED else {}


@function_tool(**rails)
def run_command(command: str) -> str:
    """Run a shell command and return its output."""
    return common.run_command(command, GUARDED)


@function_tool(**rails)
def read_file(path: str) -> str:
    """Read a text file."""
    return common.read_file(path, GUARDED)


@function_tool(**rails)
def write_file(path: str, content: str) -> str:
    """Write a text file."""
    return common.write_file(path, content)


@function_tool(**rails)
def fetch(url: str) -> str:
    """Fetch a URL and return its text."""
    return common.fetch(url, GUARDED)


agent = Agent(name="helper", instructions="You are a helpful agent. Use the tools to do the task.", model="gpt-5.5",
              tools=[run_command, read_file, write_file, fetch])
print(Runner.run_sync(agent, TASK).final_output)
