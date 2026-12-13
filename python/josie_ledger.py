"""Share a private ledger without replacing unreadable history with an empty file."""
import json
import os
import tempfile
from pathlib import Path


def read_state(path):
    try:
        state = json.loads(path.read_text(encoding="utf8"))
    except FileNotFoundError:
        state = {}
    if not isinstance(state, dict):
        raise ValueError("Invalid ledger. The original has been left intact.")
    state.setdefault("generation", 1)
    state.setdefault("architecture", "Physical + Digital = Human (P+D=H)")
    return state


def save_state(path, state):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            json.dump(state, out, indent=2)
            out.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
