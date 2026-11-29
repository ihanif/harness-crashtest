"""Trace logger: one JSON object per line, append-only. `harness-learn` reads these to turn
failures into eval cases, so log every model turn, tool call and verdict.
"""
import json
import time
import uuid
from pathlib import Path


class Trace:
    def __init__(self, path, run_id=None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.run_id = run_id or uuid.uuid4().hex[:12]

    def __call__(self, event: str, **data):
        line = json.dumps({"ts": time.time(), "run": self.run_id, "event": event, **data}, default=str)
        with self.path.open("a") as f:
            f.write(line + "\n")


def read(path, run=None) -> list[dict]:
    rows = [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]
    return [r for r in rows if run is None or r["run"] == run]


if __name__ == "__main__":
    import tempfile

    p = Path(tempfile.mkdtemp()) / "traces" / "t.jsonl"
    a, b = Trace(p), Trace(p)
    a("tool", name="buy", allowed=False)
    b("done")
    assert [r["event"] for r in read(p)] == ["tool", "done"]
    assert read(p, run=a.run_id)[0]["allowed"] is False
    print("trace ok")
