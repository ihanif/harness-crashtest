"""Run shell commands with a timeout, a scrubbed environment and capped output.

Local mode is a convenience, not a boundary: the command runs as you. Pass `image=` to run
inside Docker with no network and only `cwd` mounted, the strongest practical option (BP-P7).
"""
import os
import subprocess
from pathlib import Path

SAFE_ENV = ("PATH", "HOME", "LANG", "TERM", "TMPDIR")


def run(cmd: str, cwd=".", timeout=120, image=None, network=False, env=None, max_output=30_000) -> dict:
    if image:
        argv = ["docker", "run", "--rm", "-v", f"{Path(cwd).resolve()}:/work", "-w", "/work"]
        argv += [] if network else ["--network", "none"]
        argv += [e for k, v in (env or {}).items() for e in ("-e", f"{k}={v}")]
        argv += [image, "sh", "-c", cmd]
    else:
        argv = ["sh", "-c", cmd]
    # Secrets live in the parent's env; the child only sees SAFE_ENV plus what you pass.
    child_env = {k: os.environ[k] for k in SAFE_ENV if k in os.environ} | (env or {})
    try:
        p = subprocess.run(argv, cwd=cwd, env=child_env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"code": 124, "output": f"timed out after {timeout}s"}
    out = p.stdout + p.stderr
    if len(out) > max_output:
        half = max_output // 2
        out = f"{out[:half]}\n... [{len(out) - max_output} chars cut] ...\n{out[-half:]}"
    return {"code": p.returncode, "output": out}


if __name__ == "__main__":
    os.environ["SECRET_TOKEN"] = "leak"
    assert run("echo hi")["output"].strip() == "hi"
    assert "leak" not in run("env")["output"]
    assert run("echo $X", env={"X": "y"})["output"].strip() == "y"
    assert run("sleep 5", timeout=0.2)["code"] == 124
    big = run("python3 -c 'print(\"a\"*50000)'", max_output=1000)["output"]
    assert "chars cut" in big and len(big) < 1100
    assert run("exit 3")["code"] == 3
    print("sandbox ok")
