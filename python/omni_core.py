#!/data/data/com.termux/files/usr/bin/env python3
"""Inventory local utility files without contacting Gem."""
from pathlib import Path

if __package__:
    from .local_report import count_utilities, run
else:
    from local_report import count_utilities, run

LEDGER_FILE = Path.cwd() / "kernel_state.json"
UTILITIES_DIR = Path.home() / "@Utilities"


def inventory():
    return {"utilities": count_utilities(UTILITIES_DIR, LEDGER_FILE)}


def execute_sync_cycle():
    """Keep the historical entry point, with an explicit local-only result."""
    return run(LEDGER_FILE, "omni_core", inventory)


if __name__ == "__main__":
    raise SystemExit(execute_sync_cycle())
