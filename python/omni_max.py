#!/data/data/com.termux/files/usr/bin/env python3
"""Count local Python modules and utilities without claiming optimization."""
from pathlib import Path

if __package__:
    from .local_report import count_files, count_utilities, run
else:
    from local_report import count_files, count_utilities, run

CORE_ROOT = Path.cwd()
LEDGER_FILE = CORE_ROOT / "kernel_state.json"
UTILITIES_DIR = Path.home() / "@Utilities"


def inventory():
    return {
        "python_files": count_files(CORE_ROOT, "*.py", exclude=("omni_max.py",)),
        "utilities": count_utilities(UTILITIES_DIR, LEDGER_FILE),
    }


def execute_optimization_cycle():
    """Keep the historical entry point. A scan cannot establish learning."""
    return run(LEDGER_FILE, "omni_max", inventory)


if __name__ == "__main__":
    raise SystemExit(execute_optimization_cycle())
