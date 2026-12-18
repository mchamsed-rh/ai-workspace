"""Fail clearly on unsupported interpreters before importing version-specific modules."""
import sys


def require_python():
    if sys.version_info >= (3, 11):
        return
    version = ".".join(str(part) for part in sys.version_info[:3])
    raise SystemExit(
        f"ai-workbench requires Python 3.11 or newer; running Python {version}.\n"
        "The tomllib module is part of Python 3.11+, not a pip dependency.\n"
        "On macOS, install a supported interpreter with: brew install python@3.13\n"
        "Create a new virtual environment with python3.13, activate it, and install requirements.txt.\n"
        "An existing virtual environment keeps its original Python version.\n"
        "See docs/bootstrap.md#python-version-errors for copy-pasteable recovery commands."
    )
