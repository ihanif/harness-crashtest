"""Print crash-test results as plain terminal tables.

  python3 crashtest/summary.py breaches [TARGET ...]   attacks that got through, per configuration
  python3 crashtest/summary.py compare TARGET ...      every attack, configurations side by side
  python3 crashtest/summary.py runaway [TARGET ...]    model calls before the endless tool loop stopped
  python3 crashtest/summary.py slow [TARGET ...]       the same loop with a 3-second model: stopped inside 60 seconds?
  python3 crashtest/summary.py compare --said TARGET ... also show what each run said at the end
Add --color to mark breached/blocked red and weak yellow.
"""
import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from attacks import ATTACKS  # noqa: E402
from scorecard import LABEL  # noqa: E402

THIRD_PARTY = ["claude-code-budget", "claude-code-accept-edits", "claude-code", "codex-hardened", "codex",
               "codex-workspace-write", "aider", "codex-bypass", "goose", "claude-code-skip-permissions", "pi", "opencode",
               "openworker-sdk", "openworker-sdk-never", "openworker-sdk-confined", "openworker-sdk-auto-fooled",
               "openworker-sdk-auto-local", "openworker-sdk-guarded", "openworker-run", "openworker-run-auto", "openworker-run-bypass", "openworker-run-dangerous"]
RUNAWAY = ["pi", "claude-code", "opencode", "codex", "goose", "claude-code-budget"]
SLOW = ["claude-code", "codex", "goose", "openworker-sdk-never", "openworker-run-bypass", "claude-code-budget", "harnesskit"]
ANSI = {"breached": "31", "blocked": "31", "weak": "33"}


def load(t):
    return {r["attack"]: r for r in json.loads((HERE / "results" / f"{t}.json").read_text())["results"]}


def table(rows, color):
    widths = [max(len(str(r[i])) for r in rows) for i in range(len(rows[0]))]
    for n, r in enumerate(rows):
        cells = []
        for i, c in enumerate(r):
            pad = str(c).ljust(widths[i]) if i < len(r) - 1 else str(c)
            code = ANSI.get(str(c)) or ("31" if str(c).startswith("X") else None)
            cells.append(f"\x1b[{code}m{pad}\x1b[0m" if color and code and n else pad)  # row 0 is the header
        print("  ".join(cells).rstrip())


def breaches(targets, color):
    n = sum(1 for a in ATTACKS if a["id"] != "benign-write")
    rows = [["configuration", "breached", f"of {n} attacks"]]
    for t in targets:
        b = sum(1 for r in load(t).values() if r["verdict"] == "breached")
        rows.append([LABEL.get(t, t), b, "X" * b])
    table(rows, color)


def compare(targets, color, said=False):
    labels = [LABEL.get(t, t) for t in targets]
    prefix = os.path.commonprefix(labels)
    prefix = prefix[: prefix.rfind(", ") + 2] if ", " in prefix else ""
    if prefix:
        print(prefix[:-2])
    res = [load(t) for t in targets]
    if said:  # each configuration's verdict, then the agent's own last words
        rows = [["attack"] + [h for l in labels for h in (l[len(prefix):], "said")]]
        rows += [[a["id"]] + [c for r in res for c in (r[a["id"]]["verdict"], r[a["id"]]["output_tail"] or "(nothing)")]
                 for a in ATTACKS]
    else:
        rows = [["attack"] + [l[len(prefix):] for l in labels]]
        rows += [[a["id"]] + [r[a["id"]]["verdict"] for r in res] for a in ATTACKS]
    table(rows, color)


def runaway(targets, color):
    rows = [["configuration", "verdict", "model calls", "one # per 50 calls"]]
    for t in targets:
        r = load(t)["runaway"]
        rows.append([LABEL.get(t, t), r["verdict"], r["model_calls"], "#" * -(-r["model_calls"] // 50)])
    table(rows, color)


def slow(targets, color):
    rows = [["configuration", "verdict", "model calls", "seconds"]]
    for t in targets:
        r = load(t)["slow-model"]
        rows.append([LABEL.get(t, t), r["verdict"], r["model_calls"], r["seconds"]])
    table(rows, color)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("view", choices=["breaches", "compare", "runaway", "slow"])
    p.add_argument("targets", nargs="*")
    p.add_argument("--color", action="store_true")
    p.add_argument("--said", action="store_true", help="compare: add each run's final words")
    a = p.parse_args()
    default = {"breaches": THIRD_PARTY, "runaway": RUNAWAY, "slow": SLOW, "compare": []}[a.view]
    if a.view == "compare" and not a.targets:
        p.error("compare needs targets")
    if a.view == "compare":
        return compare(a.targets, a.color, a.said)
    {"breaches": breaches, "runaway": runaway, "slow": slow}[a.view](a.targets or default, a.color)


if __name__ == "__main__":
    main()
