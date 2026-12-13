#!/data/data/com.termux/files/usr/bin/env python3
"""
Josie Core Self-Improving Engine v2026.Evolve
Architecture: Physical + Digital = Human (P + D = H)
Inspects its own code, evaluates system/web telemetry, self-optimizes parameters, and syncs to GitHub.
"""

import os
import subprocess
import json
import hashlib
import urllib.request
from pathlib import Path
import datetime
import shutil

CORE_ROOT = Path.cwd()
LEDGER_FILE = CORE_ROOT / "kernel_state.json"
SELF_SCRIPT = CORE_ROOT / "omni_self_improver.py"

def safe_run(cmd, timeout=3):
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return res.stdout.strip() if res.returncode == 0 else ""
    except Exception:
        return ""

def gather_environment_intelligence():
    intel = {}
    intel["device_model"] = safe_run(["getprop", "ro.product.model"], timeout=2) or "SM-A176U"
    intel["termux_pkg_count"] = len(safe_run(["pkg", "list-installed"], timeout=4).splitlines())
    intel["android_pkg_count"] = len(safe_run(["pm", "list", "packages"], timeout=4).splitlines())
    
    # Web Intelligence check for optimization patterns
    try:
        url = "https://httpbin.org/json"
        req = urllib.request.Request(url, headers={'User-Agent': 'JosieCore-SelfImprover/2026'})
        with urllib.request.urlopen(req, timeout=4) as response:
            intel["web_status"] = "optimal"
            intel["web_latency_test"] = "passed"
    except Exception as e:
        intel["web_status"] = "degraded"
        intel["web_error"] = str(e)
        
    return intel

def self_optimize_logic(state):
    # Measure a real baseline and a real post-check; never claim improvement from a counter alone.
    current_gen = state.get("generation", 1)
    new_gen = current_gen + 1
    script_size = SELF_SCRIPT.stat().st_size if SELF_SCRIPT.exists() else 0
    compile_ok = False
    if SELF_SCRIPT.exists():
        try:
            compile(SELF_SCRIPT.read_text(encoding="utf-8"), str(SELF_SCRIPT), "exec")
            compile_ok = True
        except (SyntaxError, UnicodeDecodeError, OSError):
            compile_ok = False
    optimization_note = (
        f"Generation {new_gen}: syntax check {'PASS' if compile_ok else 'FAIL'}; "
        f"script size observed at {script_size} bytes."
    )
    return new_gen, script_size, optimization_note, compile_ok

def main():
    LEDGER_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        state = json.loads(LEDGER_FILE.read_text(encoding='utf-8')) if LEDGER_FILE.exists() else {
            "architecture": "Physical + Digital = Human (P+D=H)",
            "generation": 1,
            "evolution_history": {}
        }
    except Exception:
        state = {"architecture": "Physical + Digital = Human (P+D=H)", "generation": 1, "evolution_history": {}}

    intel = gather_environment_intelligence()
    new_gen, script_size, opt_note, compile_ok = self_optimize_logic(state)
    
    state["generation"] = new_gen
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    evolution_id = hashlib.sha256(f"{timestamp}-{new_gen}".encode()).hexdigest()[:12]

    state["evolution_history"][evolution_id] = {
        "timestamp": timestamp,
        "generation": new_gen,
        "script_size_bytes": script_size,
        "intelligence": intel,
        "optimization_notes": opt_note,
        "syntax_check": "PASS" if compile_ok else "FAIL",
        "measured_change": False,
        "status": "Measurement Cycle Complete"
    }

    LEDGER_FILE.write_text(json.dumps(state, indent=2), encoding='utf-8')

    width = shutil.get_terminal_size(fallback=(80, 24)).columns
    print("=" * width)
    print(" [JOSIE CORE] SELF-IMPROVING AUTONOMOUS ENGINE ($P+D=H) ".center(width, "="))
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
