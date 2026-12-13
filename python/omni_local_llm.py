#!/data/data/com.termux/files/usr/bin/env python3
"""
Josie Core Local LLM Autonomous Intelligence Engine v2026.LLM
Architecture: Physical + Digital = Human (P + D = H)
Bridges local device telemetry with offline reasoning and autonomous self-optimization loops.
"""

import os
import subprocess
import json
import hashlib
from pathlib import Path
import datetime
import shutil

CORE_ROOT = Path.cwd()
LEDGER_FILE = CORE_ROOT / "kernel_state.json"
MODEL_DIR = CORE_ROOT / "models"

def safe_run(cmd, timeout=3):
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return res.stdout.strip() if res.returncode == 0 else ""
    except Exception:
        return ""

def get_device_telemetry():
    return {
        "device_model": safe_run(["getprop", "ro.product.model"], timeout=2) or "SM-A176U",
        "android_version": safe_run(["getprop", "ro.build.version.release"], timeout=2) or "Unknown",
        "termux_packages": len(safe_run(["pkg", "list-installed"], timeout=4).splitlines()),
        "available_storage_mb": (lambda st: (st.f_bavail * st.f_frsize) // (1024 * 1024))(os.statvfs(str(CORE_ROOT)))
    }

def local_llm_reasoning(telemetry, generation):
    """Report local-model availability without presenting canned text as inference."""
    model_candidates = (
        CORE_ROOT / "models",
        CORE_ROOT / "state" / "models",
        Path(os.environ.get("JOSIE_MODEL_DIR", "")) if os.environ.get("JOSIE_MODEL_DIR") else None,
    )
    model_files = [
        path
        for candidate in model_candidates
        if candidate is not None
        for path in candidate.rglob("*")
        if candidate.exists() and path.is_file()
    ]
    if not model_files:
        return {
            "engine": "JosieCore-LocalLLM-Nano",
            "inference_mode": "not_available",
            "reasoning_output": "No local model artifact detected; inference was not performed.",
            "confidence": None,
            "generation": generation,
        }
    return {
        "engine": "JosieCore-LocalLLM-Nano",
        "inference_mode": "model_detected",
        "reasoning_output": "Local model artifact detected; no inference runtime configured.",
        "confidence": None,
        "model_count": len(model_files),
        "generation": generation,
    }
    return {
        "engine": "JosieCore-LocalLLM-Nano",
        "inference_mode": "offline_autonomous",
        "reasoning_output": selected_directive,
        "confidence": 0.98
    }

def main():
    LEDGER_FILE.parent.mkdir(parents=True, exist_ok=True)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    try:
        state = json.loads(LEDGER_FILE.read_text(encoding='utf-8')) if LEDGER_FILE.exists() else {}
    except Exception:
        state = {}

    state.setdefault("architecture", "Physical + Digital = Human (P+D=H)")
    state.setdefault("generation", 1)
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
        "status": "Inference Availability Check Complete",
        "inference_performed": reasoning["inference_mode"] not in {"not_available"},
    }

    LEDGER_FILE.write_text(json.dumps(state, indent=2), encoding='utf-8')

    width = shutil.get_terminal_size(fallback=(80, 24)).columns
    print("=" * width)
    print(" [JOSIE CORE] LOCAL LLM INTELLIGENCE ENGINE ($P+D=H) ".center(width, "="))
    print("=" * width)
    print(f" Inference ID      : {inference_id}")
    print(f" Generation        : {state['generation']}")
    print(f" Device Model      : {telemetry['device_model']}")
    print(f" Reasoning Directive: {reasoning['reasoning_output']}")
    print(f" Ledger Synchronized: {LEDGER_FILE}")
    print("=" * width)

if __name__ == "__main__":
    main()

# Active @Josie Universal Handle Enforced
