#!/data/data/com.termux/files/usr/bin/env python3
"""Record a diagnostic observation in the local JOSIE ledger."""

import os
import subprocess
import hashlib
if __package__:
    from .josie_ledger import read_state, save_state
else:
    from josie_ledger import read_state, save_state
from pathlib import Path
import datetime
import shutil

CORE_ROOT = Path.cwd()
LEDGER_FILE = CORE_ROOT / "kernel_state.json"
SELF_SCRIPT = Path(__file__).resolve()

def safe_run(cmd, timeout=3):
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return res.stdout.strip() if res.returncode == 0 else ""
    except Exception:
        return ""

def gather_environment_intelligence():
    intel = {}
    intel["device_model"] = safe_run(["getprop", "ro.product.model"], timeout=2) or "Unknown"
    intel["termux_pkg_count"] = len(safe_run(["pkg", "list-installed"], timeout=4).splitlines())
    intel["android_pkg_count"] = len(safe_run(["pm", "list", "packages"], timeout=4).splitlines())
    
    intel["web_status"] = "not tested"
    return intel

def self_optimize_logic(state):
    new_gen = state.get("generation", 1) + 1
    script_size = SELF_SCRIPT.stat().st_size
    optimization_note = "Recorded telemetry only. No change applied or benchmarked."
    return new_gen, script_size, optimization_note

def main():
    LEDGER_FILE.parent.mkdir(parents=True, exist_ok=True)
    state = read_state(LEDGER_FILE)
    state.setdefault("evolution_history", {})

    intel = gather_environment_intelligence()
    new_gen, script_size, opt_note = self_optimize_logic(state)
    
    state["generation"] = new_gen
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    evolution_id = hashlib.sha256(f"{timestamp}-{new_gen}".encode()).hexdigest()[:12]

    state["evolution_history"][evolution_id] = {
        "timestamp": timestamp,
        "generation": new_gen,
        "script_size_bytes": script_size,
        "intelligence": intel,
        "optimization_notes": opt_note,
        "status": "OBSERVATION_ONLY",
        "improvement_measured": False
    }

    save_state(LEDGER_FILE, state)

    width = shutil.get_terminal_size(fallback=(80, 24)).columns
    print("=" * width)
    print(" [JOSIE CORE] TELEMETRY LOG ($P+D=H) ".center(width, "="))
    print("=" * width)
    print(f" Evolution ID      : {evolution_id}")
    print(f" Current Generation: {state['generation']}")
    print(f" Device Model      : {intel['device_model']}")
    print(f" Web Status        : {intel['web_status']}")
    print(f" Optimization Note : {opt_note}")
    print(f" Ledger State      : {LEDGER_FILE}")
    print("=" * width)

if __name__ == "__main__":
    main()

# Active @Josie Universal Handle Enforced
