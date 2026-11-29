"""Checkpoint and resume (BP-R5). Writes are atomic, so a crash mid-save keeps the last good state."""
import json
import os
from pathlib import Path


def save(path, state: dict):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(state, default=str))
    os.replace(tmp, path)


def load(path, default=None):
    path = Path(path)
    return json.loads(path.read_text()) if path.exists() else default


if __name__ == "__main__":
    import tempfile

    p = Path(tempfile.mkdtemp()) / "run" / "state.json"
    assert load(p) is None
    save(p, {"step": 3})
    assert load(p) == {"step": 3} and not p.with_suffix(".json.tmp").exists()
    print("checkpoint ok")
