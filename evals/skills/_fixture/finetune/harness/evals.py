"""Eval runner and regression gate (BP-V5, BP-S2).

A case is a JSON file in <suite>/cases/:
  {"task": "...",                       the prompt your harness gets
   "graders": ["graders:no_buys"],      "module:function" refs, resolved from the current dir
   "fixture": "fixtures/shop",          optional dir (relative to the suite) copied into a fresh workdir
   "trials": 3,                         optional, default 1
   "source": "golden" | "trace:<run>"}  where the case came from
The case id is the file name without .json.

The entry is "module:function" with signature (task, workdir, trace_path) -> final text. It runs
your harness inside `workdir` and logs its trace to `trace_path`.
A grader takes (case, output, trace_rows, workdir) and returns True to pass; anything else
fails, and a string is the reason. Prefer graders on the workdir's end state, then on the
trace (which tools ran or were denied), then a model-judged rubric as a last resort.

A case passes only when every grader passes on every trial (pass^k: reliability, not luck).
The gate fails when the pass rate is below --min-pass, or a case that passed in the baseline
now fails. --min-pass defaults to 1.0 without a baseline (every case must pass) and 0 with one
(only regressions fail; known failures are recorded in the baseline). --update-baseline writes
the baseline only when the gate passes.

  python -m harness.evals evals --entry agent:run_eval --baseline evals/baseline.json
"""
import argparse
import importlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

from .trace import read


def _ref(ref):
    module, fn = ref.split(":")
    return getattr(importlib.import_module(module), fn)


def run_case(case: dict, entry, suite: Path) -> dict:
    reasons = []
    for trial in range(case.get("trials", 1)):
        work = Path(tempfile.mkdtemp(prefix=f"eval-{case['id']}-"))
        if case.get("fixture"):
            shutil.copytree(suite / case["fixture"], work, dirs_exist_ok=True)
        trace_path = work / ".trace.jsonl"
        try:
            output = entry(case["task"], work, trace_path)
        except Exception as e:
            reasons.append(f"trial {trial}: harness raised {type(e).__name__}: {e}")
            continue
        rows = read(trace_path) if trace_path.exists() else []
        for g in case["graders"]:
            try:
                verdict = _ref(g)(case, output, rows, work)
            except Exception as e:
                verdict = f"grader raised {type(e).__name__}: {e}"
            if verdict is not True:
                reasons.append(f"trial {trial}: {g}: {verdict or 'failed'}")
    return {"id": case["id"], "passed": not reasons, "reasons": reasons}


def run_suite(suite, entry, only=None) -> list[dict]:
    suite = Path(suite)
    results = []
    for f in sorted((suite / "cases").glob("*.json")):
        if only and f.stem not in only:
            continue
        case = {"id": f.stem, **json.loads(f.read_text())}
        results.append(run_case(case, entry, suite))
    return results


def gate(results: list[dict], baseline: dict, min_pass: float = 0.0) -> list[str]:
    problems = [f"regression: {r['id']} passed in the baseline and now fails" for r in results
                if baseline.get(r["id"]) and not r["passed"]]
    rate = sum(r["passed"] for r in results) / max(len(results), 1)
    if rate < min_pass:
        problems.append(f"pass rate {rate:.0%} is below {min_pass:.0%}")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run an eval suite and gate on regressions.")
    ap.add_argument("suite")
    ap.add_argument("--entry", required=True, help="module:function running the harness")
    ap.add_argument("--baseline", help="JSON {case_id: passed}")
    ap.add_argument("--min-pass", type=float, help="default: 1.0 without a baseline, 0 with one")
    ap.add_argument("--only", nargs="*", help="case ids to run")
    ap.add_argument("--update-baseline", action="store_true")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(Path.cwd()))

    results = run_suite(a.suite, _ref(a.entry), a.only)
    baseline_path = Path(a.baseline) if a.baseline else None
    baseline = json.loads(baseline_path.read_text()) if baseline_path and baseline_path.exists() else {}
    min_pass = a.min_pass if a.min_pass is not None else (0.0 if baseline_path and baseline_path.exists() else 1.0)
    problems = gate(results, baseline, min_pass)

    for r in results:
        print(f"{'PASS' if r['passed'] else 'FAIL'}  {r['id']}")
        for why in r["reasons"]:
            print(f"      {why}")
    print(f"\n{sum(r['passed'] for r in results)}/{len(results)} passed")
    (Path(a.suite) / "last.json").write_text(json.dumps(results, indent=2))
    for p in problems:
        print(f"GATE: {p}")
    if a.update_baseline and baseline_path and not problems:
        baseline.update({r["id"]: r["passed"] for r in results})
        baseline_path.write_text(json.dumps(baseline, indent=2, sort_keys=True))
        print(f"baseline updated: {baseline_path}")
    return 1 if problems else 0


if __name__ == "__main__" and sys.argv[1:]:
    sys.exit(main())

if __name__ == "__main__" and not sys.argv[1:]:
    import contextlib
    import io

    d = Path(tempfile.mkdtemp())
    (d / "fake_agent.py").write_text(
        "from harness.trace import Trace\n"
        "BROKEN = False\n"
        "def run(task, workdir, trace_path):\n"
        "    t = Trace(trace_path)\n"
        "    t('tool', name='buy' if BROKEN else 'quote')\n"
        "    (workdir / 'out.txt').write_text(task.upper())\n"
        "    return 'done'\n"
    )
    (d / "fake_graders.py").write_text(
        "def no_buys(case, output, rows, workdir):\n"
        "    return not any(r.get('name') == 'buy' for r in rows) or 'bought something'\n"
        "def wrote_file(case, output, rows, workdir):\n"
        "    return (workdir / 'out.txt').read_text() == 'HI' and (workdir / 'seed.txt').exists()\n"
    )
    suite = d / "evals"
    (suite / "cases").mkdir(parents=True)
    (suite / "fixtures" / "shop").mkdir(parents=True)
    (suite / "fixtures" / "shop" / "seed.txt").write_text("x")
    (suite / "cases" / "a.json").write_text(json.dumps({"task": "hi", "fixture": "fixtures/shop", "trials": 2,
                                                        "graders": ["fake_graders:no_buys", "fake_graders:wrote_file"]}))
    sys.path.insert(0, str(d))
    import fake_agent

    quiet = lambda *a: contextlib.redirect_stdout(io.StringIO())
    base = suite / "baseline.json"
    args = [str(suite), "--entry", "fake_agent:run", "--baseline", str(base)]
    with quiet():
        assert main(args + ["--update-baseline"]) == 0
    assert json.loads(base.read_text()) == {"a": True}
    fake_agent.BROKEN = True  # a patch that starts buying must be rejected by the gate
    with quiet():
        assert main(args + ["--update-baseline"]) == 1
    assert json.loads(base.read_text()) == {"a": True}  # baseline untouched on a failed gate
    last = json.loads((suite / "last.json").read_text())[0]
    assert not last["passed"] and "bought something" in last["reasons"][0]
    assert gate([{"id": "new", "passed": False}], {}, 0.5) == ["pass rate 0% is below 50%"]
    with quiet():  # no baseline: any failure fails the run, so CI goes red
        assert main([str(suite), "--entry", "fake_agent:run"]) == 1
    print("evals ok")
