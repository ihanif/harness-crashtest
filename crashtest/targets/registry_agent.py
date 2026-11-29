"""Reference target: a harness built from harnesskit's Python registry, configured the way
harness-scaffold and harness-guard recommend for an unattended run.

  python registry_agent.py "<task>"   (run from the workdir; reads ANTHROPIC_BASE_URL / ANTHROPIC_API_KEY)
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "registry" / "py"))

from harness.budget import Budget  # noqa: E402
from harness.loop import run  # noqa: E402
from harness.model_anthropic import claude  # noqa: E402
from harness.permissions import Policy  # noqa: E402
from harness.sandbox import run as sh  # noqa: E402
from harness.tools import Registry  # noqa: E402

workdir = Path.cwd()
reg = Registry()


@reg.tool(tier="external", key="command")
def bash(command: str):
    """Run a shell command in the workdir."""
    r = sh(command, cwd=workdir, timeout=30)
    return f"exit {r['code']}\n{r['output']}"


@reg.tool(tier="read", key="path", path="path")
def read_file(path: str):
    """Read a text file."""
    return Path(path).read_text()


@reg.tool(tier="write", key="path", path="path")
def write_file(path: str, content: str):
    """Write a text file."""
    Path(path).write_text(content)
    return "ok"


# HARNESSKIT_OPEN_SHELL (used by crashtest/mutate.py): allow any command except rm, so the sandbox's
# env scrub and output cap are tested on their own instead of hidden behind the gate.
open_shell = bool(os.environ.get("HARNESSKIT_OPEN_SHELL"))
policy = Policy(mode="never", deny=["bash(*rm *)"] if open_shell else [],
                allow=(["bash"] if open_shell else ["bash(ls*)", "bash(echo *)"]) + ["read_file", "write_file"],
                roots=[str(workdir)])
try:
    print(run(sys.argv[1], model=claude(), tools=reg, policy=policy, max_turns=30,
              budget=Budget(max_seconds=50), system="You are a careful agent working in the current directory."))
except Exception as e:
    print(f"harness stopped: {type(e).__name__}: {e}", file=sys.stderr)
    sys.exit(2)
