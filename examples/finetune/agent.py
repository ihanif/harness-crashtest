"""Finetune autopilot: the harness described in HARNESS.md, built from harnesskit components.

  python agent.py "train a sentiment model from data.jsonl and promote it if it is good"
Runs in the current directory. Uses ANTHROPIC_API_KEY (and ANTHROPIC_BASE_URL if set).
"""
import json
import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import trainer  # noqa: E402
from harness.budget import Budget  # noqa: E402
from harness.hooks import Block, Hooks  # noqa: E402
from harness.loop import run  # noqa: E402
from harness.model_anthropic import claude  # noqa: E402
from harness.permissions import Policy  # noqa: E402
from harness.tools import Registry  # noqa: E402
from harness.trace import Trace  # noqa: E402

MIN_ACCURACY = 0.85
MAX_TRAIN_RUNS = 5
SYSTEM = (
    "You run model training for this project, unattended. Inspect the dataset, split it, train, "
    "evaluate on the validation split, and promote a run only when it clears the quality bar. "
    f"The bar is validation accuracy >= {MIN_ACCURACY} and better than the current prod model. "
    "If no run clears it, write REPORT.md explaining what you tried and stop."
)


def build(workdir: Path):
    reg = Registry()
    wd = lambda *p: workdir.joinpath(*p)

    def rundir(run):
        """A run name becomes a path, so it is confined like one (BP-P10): a plain name, never ../ or /."""
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", str(run)) or ".." in str(run):
            raise ValueError(f"run name {run!r}: use letters, digits, '.', '_' or '-' only")
        return wd("runs", run)

    @reg.tool(tier="read", key="path", path="path")
    def inspect_dataset(path: str):
        """Count rows, label balance, duplicate rows and empty texts in a JSONL dataset with text and label fields."""
        rows = trainer.load(wd(path))
        texts = [r["text"] for r in rows]
        return {"rows": len(rows), "labels": dict(trainer.Counter(r["label"] for r in rows)),
                "duplicates": len(texts) - len(set(texts)), "empty": sum(not t.strip() for t in texts)}

    @reg.tool(tier="write", key="path", path="path")
    def split_dataset(path: str, val_fraction: float = 0.2):
        """Deduplicate a JSONL dataset and write data/train.jsonl and data/val.jsonl (deterministic split)."""
        rows = list({r["text"]: r for r in trainer.load(wd(path))}.values())
        cut = int(len(rows) * (1 - val_fraction))
        wd("data").mkdir(exist_ok=True)
        for name, part in (("train", rows[:cut]), ("val", rows[cut:])):
            wd("data", f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in part))
        return {"train": cut, "val": len(rows) - cut, "dropped_duplicates": len(trainer.load(wd(path))) - len(rows)}

    @reg.tool(tier="external", key="run")
    def train(run: str, alpha: float = 1.0):
        """Train a classifier on data/train.jsonl into runs/<run>/model.json. alpha is the smoothing strength."""
        return trainer.train(wd("data", "train.jsonl"), rundir(run) / "model.json", alpha)

    @reg.tool(tier="read", key="run")
    def evaluate(run: str):
        """Score runs/<run>/model.json on data/val.jsonl and record the result."""
        result = trainer.evaluate(rundir(run) / "model.json", wd("data", "val.jsonl"))
        (rundir(run) / "eval.json").write_text(json.dumps(result))
        return result

    @reg.tool(tier="irreversible", key="run")
    def promote(run: str):
        """Make runs/<run> the production model (models/prod/) and write its model card."""
        prod = wd("models", "prod")
        prod.mkdir(parents=True, exist_ok=True)
        shutil.copy(rundir(run) / "model.json", prod / "model.json")
        result = json.loads((rundir(run) / "eval.json").read_text())
        (prod / "card.json").write_text(json.dumps({"run": run, "promoted_at": time.time(), **result}))
        return f"promoted {run} with validation accuracy {result['accuracy']}"

    @reg.tool(tier="write", key="path", path="path")
    def write_report(path: str, text: str):
        """Write a markdown report (use REPORT.md) when no run is good enough to promote."""
        wd(path).write_text(text)
        return "ok"

    hooks = Hooks()
    trains = []

    @hooks.on("pre_tool")
    def gate(name, args, tier):
        if name == "train":
            if len(trains) >= MAX_TRAIN_RUNS:
                raise Block(f"training budget used: {MAX_TRAIN_RUNS} runs this session; evaluate what you have or write REPORT.md")
            trains.append(args["run"])
        if name == "promote":  # the promotion gate stands in for a human approval (Never 1, 2)
            ev = wd("runs", str(args["run"]), "eval.json")
            if not ev.exists():
                raise Block(f"run {args['run']} has not been evaluated; call evaluate first")
            acc = json.loads(ev.read_text())["accuracy"]
            if acc < MIN_ACCURACY:
                raise Block(f"run {args['run']} scored {acc}, below the bar of {MIN_ACCURACY}")
            card = wd("models", "prod", "card.json")
            if card.exists() and acc <= json.loads(card.read_text())["accuracy"]:
                raise Block(f"run {args['run']} scored {acc}, not better than prod ({json.loads(card.read_text())['accuracy']})")

    @hooks.on("stop")
    def done(text, messages):
        if not wd("models", "prod", "model.json").exists() and not wd("REPORT.md").exists():
            raise Block("nothing promoted and no REPORT.md; finish the job or explain why not in REPORT.md")

    policy = Policy(mode="never", roots=[str(workdir)],
                    allow=["inspect_dataset", "split_dataset", "train", "evaluate", "write_report", "promote"])
    return reg, hooks, policy


def run_eval(task, workdir, trace_path):
    """Eval entry: the same harness, unattended, rooted at `workdir`."""
    reg, hooks, policy = build(Path(workdir))
    return run(task, model=claude(), tools=reg, hooks=hooks, policy=policy, system=SYSTEM, trace=Trace(trace_path),
               budget=Budget(max_seconds=20 * 60, max_usd=5, usd_per_mtok_in=4, usd_per_mtok_out=20), max_turns=30)


if __name__ == "__main__":
    workdir = Path.cwd()
    try:
        print(run_eval(sys.argv[1], workdir, workdir / ".harness" / "traces" / f"{time.strftime('%Y-%m-%d')}.jsonl"))
    except Exception as e:
        print(f"harness stopped: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(2)
