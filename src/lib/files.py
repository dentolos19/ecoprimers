"""Locates the templates and prompts, which the Worker reads from a vendored package (decision 0003)."""

from pathlib import Path


def root() -> Path:
    try:
        import ecoprimers_files  # ty: ignore[import-not-found] - Linked into python_modules by scripts/vendor.py.
    except ImportError:
        return Path(__file__).resolve().parents[1]
    return Path(ecoprimers_files.__file__).parent
