"""Vendors the Worker's Python packages into `src/python_modules`, which Alchemy uploads as-is.

It resolves `pyproject.toml` against the Pyodide wheel index with uv, as `pywrangler sync` and Alchemy do, applies
the Pillow backports from `patch_pillow.py` (decision 0002), and links the templates and prompts into the
`ecoprimers_files` package, since Alchemy uploads only `.py` files from `src/` (decision 0003). Alchemy follows the
links, so `alchemy dev` reloads edited templates. It skips the resolution while `pyproject.toml` and these scripts are
unchanged.
"""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

from patch_pillow import patch_pillow

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src"
VENDOR = SOURCE / "python_modules"
STAGING = ROOT / ".tmp" / "vendor"
TOKEN = STAGING / "synced"
FILES = VENDOR / "ecoprimers_files"

# Python 3.14 follows from the compatibility date in alchemy.run.ts; keep both in step.
PYTHON_VERSION = "3.14"
INTERPRETER = "cpython-3.14.2-emscripten-wasm32-musl"
INDEX = "https://index.pyodide.org/314.0.7"
# pywrangler and Alchemy always add the `workers` SDK to the vendored packages.
EXTRA_REQUIREMENTS = ["workers-runtime-sdk"]


def uv(*args: str, **kwargs) -> None:
    subprocess.run(["uv", *args], check=True, cwd=ROOT, **kwargs)


def fingerprint() -> str:
    digest = hashlib.sha256(f"{INTERPRETER}\0{INDEX}\0".encode())
    for path in (
        ROOT / "pyproject.toml",
        Path(__file__),
        Path(__file__).with_name("patch_pillow.py"),
    ):
        digest.update(path.read_bytes())
    return digest.hexdigest()


def vendor() -> None:
    STAGING.mkdir(parents=True, exist_ok=True)
    extra = STAGING / "requirements.extra.txt"
    extra.write_text("\n".join(EXTRA_REQUIREMENTS) + "\n")
    lockfile = STAGING / "pylock.toml"
    uv(
        "pip",
        "compile",
        "pyproject.toml",
        str(extra),
        "--python",
        INTERPRETER,
        "--extra-index-url",
        INDEX,
        "--index-strategy",
        "unsafe-best-match",
        "--no-header",
        "--no-build",
        "--quiet",
        "-o",
        str(lockfile),
    )
    venv = STAGING / "venv"
    uv("venv", str(venv), "--python", INTERPRETER, "--clear", "--quiet")
    uv(
        "pip",
        "install",
        "--no-build",
        "--quiet",
        "-r",
        str(lockfile),
        "--preview-features",
        "pylock",
        env={**os.environ, "VIRTUAL_ENV": str(venv)},
    )
    shutil.rmtree(VENDOR, ignore_errors=True)
    shutil.copytree(venv / "lib" / f"python{PYTHON_VERSION}" / "site-packages", VENDOR)
    (VENDOR / "pyvenv.cfg").touch()
    patch_pillow(VENDOR / "PIL")


def link_files() -> None:
    shutil.rmtree(FILES, ignore_errors=True)
    FILES.mkdir()
    (FILES / "__init__.py").write_text(
        '"""Templates and prompts for the Worker, linked by scripts/vendor.py."""\n'
    )
    for name in ("prompts", "templates"):
        (FILES / name).symlink_to(Path("..", "..", name))


def main() -> None:
    token = fingerprint()
    current = (
        TOKEN.exists()
        and TOKEN.read_text() == token
        and (VENDOR / "pyvenv.cfg").exists()
    )
    if "--force" in sys.argv or not current:
        vendor()
        TOKEN.write_text(token)
    link_files()


if __name__ == "__main__":
    main()
