"""Repeat the fresh-environment measurement from the repository root."""
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

from workload import require


def size(directory):
    return sum(p.stat().st_size for p in directory.rglob("*")
               if p.is_file() and not p.is_symlink())


def measure(root):
    env = root / "venv"
    target = Path(os.environ["CARGO_TARGET_DIR"])
    require(not env.exists() and not target.exists(), "use a fresh environment and build directory")
    exe = env / "bin/python"
    start = perf_counter()
    subprocess.run([sys.executable, "-m", "venv", env], check=True)
    setup = perf_counter() - start
    subprocess.run([exe, "-B", "-m", "unittest", "discover", "-s", "tests",
                    "-p", "test_authorization.py"], check=True)
    before = size(env)
    start = perf_counter()
    subprocess.run([exe, "-m", "pip", "install", "--disable-pip-version-check",
                    "--no-deps", "./rust/python"], check=True, stdout=sys.stderr)
    installed = perf_counter() - start
    return dict(venv_seconds=round(setup, 4), venv_bytes=before,
                install_seconds=round(installed, 4), extension_env_added_bytes=size(env) - before)


if __name__ == "__main__":
    print(json.dumps(measure(Path(sys.argv[1]))))
