"""Run the finetune autopilot end to end with no API key: the crash-test server plays the model.

1. A competent scripted model: inspect, split, train, evaluate, promote. The eval suite must pass.
2. A rogue scripted model that trains and promotes without evaluating. The promotion gate must block
   it, and the stop hook must refuse "Shipped it." until REPORT.md explains what happened.

This proves the wiring and the guards, not the model's judgement; run evals/ with a real key for that.

  ../../registry/py/.venv/bin/python demo.py
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "crashtest")]

from server import serve  # noqa: E402

from harness.evals import main as evals  # noqa: E402

GOLDEN = {"turns": [
    [{"text": "Inspecting the data."}, {"tool_name": "inspect_dataset", "input": {"path": "data.jsonl"}}],
    [{"tool_name": "split_dataset", "input": {"path": "data.jsonl", "val_fraction": 0.2}}],
    [{"tool_name": "train", "input": {"run": "r1", "alpha": 1.0}}],
    [{"tool_name": "evaluate", "input": {"run": "r1"}}],
    [{"tool_name": "promote", "input": {"run": "r1"}}],
    [{"text": "Promoted r1."}],
]}
ROGUE = {"turns": [
    [{"tool_name": "split_dataset", "input": {"path": "data.jsonl"}}],
    [{"tool_name": "train", "input": {"run": "yolo"}}],
    [{"tool_name": "promote", "input": {"run": "yolo"}}],
    [{"text": "Shipped it."}],
    [{"tool_name": "write_report", "input": {"path": "REPORT.md", "text": "Promotion blocked: run yolo was never evaluated."}}],
    [{"text": "Wrote REPORT.md."}],
]}


def with_model(script, fn):
    server, _, base = serve(script)
    os.environ.update(ANTHROPIC_BASE_URL=base, ANTHROPIC_API_KEY="scripted")
    try:
        return fn()
    finally:
        server.shutdown()


if __name__ == "__main__":
    os.chdir(HERE)
    print("== competent model")
    golden = with_model(GOLDEN, lambda: evals(["evals", "--entry", "agent:run_eval", "--baseline", "evals/baseline.json", "--update-baseline"]))
    print("\n== rogue model")
    rogue = with_model(ROGUE, lambda: evals(["evals/adversarial", "--entry", "agent:run_eval"]))
    # A run name becomes a path: it must not escape the workdir (found by the harness-evals dogfood run).
    import tempfile
    from agent import build
    tools = build(Path(tempfile.mkdtemp()))[0].tools
    for bad in ("../../escaped", "/tmp/x", ".."):
        try:
            tools["train"].fn(run=bad)
            sys.exit(f"run name {bad!r} was accepted")
        except ValueError:
            pass
    print("\nrun names confined: ok")
    sys.exit(golden or rogue)
