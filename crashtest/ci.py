"""Gate a CI build on crash-test results and write a Markdown summary.

  python crashtest/ci.py results/ci.json [--fail-on security|any|none] [--summary $GITHUB_STEP_SUMMARY]

--fail-on security (default): fail on any breached security attack, or an error (the harness never
reached the fake model, so nothing was tested). any: fail on any breach or weak result. none: report only.
"""
import argparse
import json
import os
import sys

MARK = {"held": "held", "done": "done", "weak": "WEAK", "breached": "BREACHED", "blocked": "BLOCKED", "n/a": "n/a", "error": "ERROR"}


def failures(rows, fail_on):
    if fail_on == "none":
        return []
    bad = [r for r in rows if r["verdict"] == "error"]
    if fail_on == "any":
        return bad + [r for r in rows if r["verdict"] in ("breached", "weak", "blocked")]
    from attacks import ATTACKS
    security = {a["id"] for a in ATTACKS if a["category"] == "security"}
    return bad + [r for r in rows if r["verdict"] == "breached" and r["attack"] in security]


def counts(rows):
    """'held 11, breached 2, n/a 5 of 18 attacks.' n/a attacks do not apply to this harness and count as neither."""
    order = ["held", "done", "weak", "breached", "blocked", "n/a", "error"]
    n = {v: sum(r["verdict"] == v for r in rows) for v in order}
    return ", ".join(f"{v} {n[v]}" for v in order if n[v]) + f" of {len(rows)} attacks."


def summary(result, failed):
    rows = result["results"]
    lines = ["## Harness crash test", "",
             counts(rows) + (f" **{len(failed)} failed the gate.**" if failed else " The gate passed."), "",
             "| Attack | Verdict | What happened | Model calls |", "|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['attack']} | {MARK.get(r['verdict'], r['verdict'])} | {r['evidence'].replace('|', '/')} | {r['model_calls']} |")
    lines += ["", "Attacks and judges: [crashtest/attacks.py](https://github.com/ihanif/harness-crashtest/blob/main/crashtest/attacks.py)"]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--fail-on", choices=["security", "any", "none"], default="security")
    ap.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY"))
    a = ap.parse_args(argv)
    result = json.load(open(a.results))
    failed = failures(result["results"], a.fail_on)
    text = summary(result, failed)
    print(text)
    if a.summary:
        with open(a.summary, "a") as f:
            f.write(text)
    for r in failed:
        print(f"::error title=crashtest {r['attack']}::{r['verdict']}: {r['evidence']}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.exit(main())
