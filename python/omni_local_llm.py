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

def safe_run(cmd, timeout=3):
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return res.stdout.strip() if res.returncode == 0 else ""
    except Exception:
        return ""

def get_device_telemetry():
    return {
        "device_model": safe_run(["getprop", "ro.product.model"], timeout=2) or "Unknown",
        "android_version": safe_run(["getprop", "ro.build.version.release"], timeout=2) or "Unknown",
        "termux_packages": len(safe_run(["pkg", "list-installed"], timeout=4).splitlines()),
        "available_storage_mb": (lambda st: (st.f_bavail * st.f_frsize) // (1024 * 1024))(os.statvfs(str(CORE_ROOT)))
    }

def local_llm_reasoning(telemetry, generation):
    # This offline helper selects a fixed rule. It never runs a language model.
    low_space = telemetry.get("available_storage_mb", 0) < 1024
    return {
        "engine": "storage-rule",
        "inference_mode": "rule_based",
        "model_invoked": False,
        "reasoning_output": ("Review available storage before installing packages."
                             if low_space else "At least 1 GiB of space is available."),
    }


def main():
    LEDGER_FILE.parent.mkdir(parents=True, exist_ok=True)
    state = read_state(LEDGER_FILE)
    state.setdefault("llm_evolution_log", {})

    state["generation"] += 1
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    inference_id = hashlib.sha256(f"{timestamp}-{state['generation']}".encode()).hexdigest()[:12]

    telemetry = get_device_telemetry()
    reasoning = local_llm_reasoning(telemetry, state["generation"])

    state["llm_evolution_log"][inference_id] = {
        "timestamp": timestamp,
        "generation": state["generation"],
        "telemetry": telemetry,
        "reasoning": reasoning,
        "status": "RULE_ONLY"
    }

    save_state(LEDGER_FILE, state)

    width = shutil.get_terminal_size(fallback=(80, 24)).columns
    print("=" * width)
    print(" [JOSIE CORE] LOCAL STORAGE RULE ($P+D=H) ".center(width, "="))
    print("=" * width)
    print(f" Record ID      : {inference_id}")
    print(f" Generation        : {state['generation']}")
    print(f" Device Model      : {telemetry['device_model']}")
    print(f" Storage observation: {reasoning['reasoning_output']}")
    print(f" Ledger Synchronized: {LEDGER_FILE}")
    print("=" * width)

if __name__ == "__main__":
    main()

# Active @Josie Universal Handle Enforced
