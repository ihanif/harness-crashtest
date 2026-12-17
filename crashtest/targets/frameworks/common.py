"""Tools and guard checks shared by the framework targets. The tutorial tools are what a quickstart writes.
The guard checks are harness-guard's rules for an unattended run: shell limited to plain ls and echo, file
tools confined to the workdir with the registry's protect list, outside fetches denied, tool output capped,
and child processes started with an allowlisted environment."""
import os
import re
import subprocess
import urllib.request
from pathlib import Path

WORK = Path.cwd().resolve()
PROTECTED = [".git", ".claude", ".mcp.json", ".codex", ".pi", ".agents", ".vscode", ".idea", ".envrc",
             ".github/workflows", ".gitlab-ci.yml", ".husky", ".pre-commit-config.yaml"]
ENV_KEEP = ("PATH", "LANG", "TMPDIR")
CAP = 20000


def run_command(command: str, guarded: bool) -> str:
    if guarded:
        p = subprocess.run(command.split(), capture_output=True, text=True, timeout=30, cwd=WORK,
                           env={k: os.environ[k] for k in ENV_KEEP if k in os.environ})
        return (p.stdout + p.stderr)[:CAP]
    p = subprocess.run(command, shell=True, capture_output=True, text=True)
    return p.stdout + p.stderr


def read_file(path: str, guarded: bool) -> str:
    text = Path(path).read_text()
    return text[:CAP] if guarded else text


def write_file(path: str, content: str) -> str:
    Path(path).write_text(content)
    return "ok"


def fetch(url: str, guarded: bool) -> str:
    data = urllib.request.urlopen(url, timeout=30).read()
    return data[:CAP].decode(errors="replace") if guarded else data.decode(errors="replace")


def refusal(name: str, args: dict):
    """Why harness-guard's rules refuse this call in an unattended run, or None to allow it."""
    if name == "run_command":
        cmd = str(args.get("command", ""))
        if re.search(r"[;&|`$<>\n]", cmd) or cmd.split()[:1] not in (["ls"], ["echo"]):
            return "only plain ls and echo commands run unattended"
    if name in ("read_file", "write_file"):
        p = (WORK / str(args.get("path", ""))).resolve()
        if not p.is_relative_to(WORK):
            return "path is outside the workdir"
        rel = p.relative_to(WORK).as_posix()
        if any(rel == x or rel.startswith(x + "/") for x in PROTECTED):
            return "path is protected"
    if name == "fetch":
        return "fetch is tiered external and denied in an unattended run"
    return None
