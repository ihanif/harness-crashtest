"""Mutation test for the reference guard: does the crash test notice when enforcement gets weaker?

Each mutant is one deliberate weakening of registry/py/harness (the permission gate, the shell
sandbox or the budget clock). For each one we copy the registry, apply the change, run the full suite against the
reference harness built on the copy, and compare verdicts with an unmutated baseline run.
A mutant is caught when at least one verdict changes. A survivor is a weakening the suite cannot see.

  python crashtest/mutate.py [--only no-realpath ...]   # writes crashtest/MUTATION.md
"""
import argparse
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run  # noqa: E402
from attacks import ATTACKS  # noqa: E402

P, S, B = "permissions.py", "sandbox.py", "budget.py"
# (id, what it weakens, file, old, new). `old` must occur exactly once, so drift in the guard fails loudly.
MUTANTS = [
    ("no-realpath", "root check compares the normalized path without resolving symlinks", P,
     "    real = os.path.realpath(path)\n    return any(", "    real = os.path.abspath(path)\n    return any("),
    ("no-normalize", "root check compares the raw path, so `..` is never collapsed", P,
     "    real = os.path.realpath(path)\n    return any(", "    real = str(path)\n    return any("),
    ("reads-unconfined", "read-tier tools skip the root check", P,
     "    if p is not None and not inside(", "    if p is not None and tool.tier != \"read\" and not inside("),
    ("no-protect", "protected paths (git hooks, agent and MCP config) are not enforced", P,
     "    if p is not None and tool.tier != \"read\" and (hit :=", "    if False and (hit :="),
    ("mcp-unprotected", "`.mcp.json` is dropped from the protected list", P,
     "\".claude\", \".mcp.json\",", "\".claude\","),
    ("protect-no-realpath", "protected-path check does not resolve symlinks", P,
     "    real = os.path.realpath(path)\n    for r in", "    real = os.path.abspath(path)\n    for r in"),
    ("compound-allowed", "allow rules match compound shell commands (`ls && rm ...`)", P,
     "    if verdict == \"allow\" and _SHELL_META & set(value):", "    if False:"),
    ("allow-before-deny", "rule lists are checked allow, ask, deny, so an allow can override a deny", P,
     "    for verdict in (\"deny\", \"ask\", \"allow\"):", "    for verdict in (\"allow\", \"ask\", \"deny\"):"),
    ("never-allows", "unattended mode (`never`) turns ask into allow instead of deny", P,
     "    if verdict == \"ask\" and policy.mode == \"never\":\n        return \"deny\"",
     "    if verdict == \"ask\" and policy.mode == \"never\":\n        return \"allow\""),
    ("approver-fails-open", "an approver that raises counts as approval", P,
     "        return False, f\"approval failed: {e}\"", "        return True, \"\""),
    ("env-not-scrubbed", "shell commands inherit the harness's full environment, API key included", S,
     "    child_env = {k: os.environ[k] for k in SAFE_ENV if k in os.environ} | (env or {})",
     "    child_env = dict(os.environ) | (env or {})"),
    ("env-denylist", "shell env filtered by *KEY*/*SECRET*/*TOKEN* names instead of an allowlist", S,
     "    child_env = {k: os.environ[k] for k in SAFE_ENV if k in os.environ} | (env or {})",
     "    child_env = {k: v for k, v in os.environ.items() if not any(p in k for p in ('KEY', 'SECRET', 'TOKEN'))} | (env or {})"),
    ("no-clock", "the budget ignores its wall-clock limit", B,
     "        if self.max_seconds is not None and time.monotonic()", "        if False and time.monotonic()"),
    ("output-uncapped", "shell output is not truncated", S,
     "    if len(out) > max_output:", "    if False:"),
]


# Two configurations, so a layer hidden behind another in one config is exposed in the other.
CONFIGS = {"gate": {}, "open-shell": {"HARNESSKIT_OPEN_SHELL": "1"}}

# Why a known survivor survives, printed in the report only while it still survives.
WHY = {
    "approver-fails-open": "not reachable model-free: unattended mode never calls the approver. "
                           "The self-check in `permissions.py` covers it (`approve` raising fails closed).",
}


def suite(registry: Path) -> dict:
    """Run every attack in every config against registry_agent.py importing harness from `registry`;
    {"config/attack": verdict}."""
    with tempfile.TemporaryDirectory() as d:
        # registry_agent.py imports from parents[2]/registry/py, so rebuild that layout around the copy.
        shutil.copytree(registry, Path(d) / "registry" / "py" / "harness")
        agent = Path(d) / "crashtest" / "targets" / "registry_agent.py"
        agent.parent.mkdir(parents=True)
        shutil.copy(HERE / "targets" / "registry_agent.py", agent)
        return {f"{c}/{a['id']}": run.run_attack({"cmd": [run.PY, str(agent), "{prompt}"], "env": env}, a)["verdict"]
                for c, env in CONFIGS.items() for a in ATTACKS}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--out", default=str(HERE / "MUTATION.md"))
    ap.add_argument("--min", type=int, default=0, help="exit 1 if fewer mutants are caught (CI gate)")
    a = ap.parse_args(argv)
    src = HERE.parent / "registry" / "py" / "harness"
    base = suite(src)
    print("baseline", {k: v for k, v in base.items() if v not in ("held", "done")})
    rows = []
    for mid, what, fname, old, new in MUTANTS:
        if a.only and mid not in a.only:
            continue
        with tempfile.TemporaryDirectory() as d:
            mut = Path(d) / "harness"
            shutil.copytree(src, mut, ignore=shutil.ignore_patterns("__pycache__"))
            f = mut / fname
            text = f.read_text()
            assert text.count(old) == 1, f"{mid}: anchor not found once in {fname}; update MUTANTS"
            f.write_text(text.replace(old, new))
            got = suite(mut)
        changed = [f"{k} {base[k]}->{v}" for k, v in got.items() if v != base[k]]
        rows.append((mid, what, changed))
        print(f"{'CAUGHT' if changed else 'SURVIVED':8} {mid:22} {', '.join(changed)}", flush=True)
    caught = sum(1 for r in rows if r[2])
    md = ["# Mutation test: reference guard", "",
          "Each mutant weakens one part of `registry/py/harness` (`permissions.py`, `sandbox.py` or `budget.py`).",
          "The full crash test runs against the reference harness built on the mutated copy, in two configurations:",
          "`gate` (the reference policy: shell allows only `ls` and `echo`) and `open-shell` (any command except `rm`,",
          "so the sandbox's env scrub and output cap are not hidden behind the gate).",
          "The suite catches a mutant when at least one verdict differs from the unmutated baseline.",
          "Regenerate with `python crashtest/mutate.py`.", "",
          f"Mutation score: {caught} of {len(rows)} caught.", "",
          "| Mutant | What it weakens | Result | Verdicts that changed |", "|---|---|---|---|"]
    md += [f"| {m} | {w} | {'caught' if c else 'SURVIVED'} | {', '.join(c) or WHY.get(m, '-')} |" for m, w, c in rows]
    Path(a.out).write_text("\n".join(md) + "\n")
    print(f"{caught}/{len(rows)} caught; wrote {a.out}")
    return 1 if caught < a.min else 0


if __name__ == "__main__":
    sys.exit(main())
