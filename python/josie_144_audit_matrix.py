#!/data/data/com.termux/files/usr/bin/python3
"""Read-only JSI diagnostics with explicit coverage for all 144 slots."""

import os
import json
import time
import glob
from collections import Counter
import ast
import subprocess
from pathlib import Path

HOME = Path(os.getenv("HOME", "/data/data/com.termux/files/home"))
PREFIX = Path(os.getenv("PREFIX", "/data/data/com.termux/files/usr"))
JSI_DIR = HOME / "JOSIE_PROJECTS" / "jsi"
AUDIT_DIR = HOME / "storage" / "shared" / "Download" / "Android_Audit"
TARGET_JSON = AUDIT_DIR / "josie_144_audit_matrix.json"
RISH_BIN = "/data/data/com.termux/files/usr/bin/rish"

def run_rish(command_string):
    """Execute a single-line Shizuku rish command safely."""
    try:
        response = subprocess.run(
            [RISH_BIN, "-c", command_string],
            capture_output=True,
            text=True,
            env=os.environ,
            timeout=10
        )
        if response.returncode == 0:
            return response.stdout.strip()
    except Exception:
        pass
    return None

def run_cmd(args, timeout_sec=15):
    """Execute standard command safely with custom timeout."""
    try:
        res = subprocess.run(args, capture_output=True, text=True, timeout=timeout_sec)
        return res.returncode == 0, res.stdout.strip()
    except Exception as e:
        return False, str(e)

def shutil_which(cmd):
    """Utility to check binary presence without using which command."""
    path_dirs = os.getenv("PATH", "").split(":")
    if str(PREFIX / "bin") not in path_dirs:
        path_dirs.append(str(PREFIX / "bin"))
    if str(HOME / "bin") not in path_dirs:
        path_dirs.append(str(HOME / "bin"))
        
    for pdir in path_dirs:
        candidate = Path(pdir) / cmd
        if candidate.exists() and candidate.is_file() and os.access(candidate, os.X_OK):
            return True
    return False

def read_text(path):
    try:
        return path.read_text(encoding="utf8")
    except (OSError, UnicodeError):
        return ""


def perform_144_checks():
    """Execute 144 systematic verification checks."""
    checks = []
    
    # 1. Environment & Paths (Checks 1-10)
    checks.append(("Check 001: Termux Home Directory Exists", HOME.exists()))
    checks.append(("Check 002: JSI Workspace Directory Exists", JSI_DIR.exists()))
    checks.append(("Check 003: Android Audit Directory Exists", AUDIT_DIR.exists()))
    checks.append(("Check 004: PREFIX Environment Variable Set", bool(os.getenv("PREFIX"))))
    checks.append(("Check 005: PATH Environment Variable Set", bool(os.getenv("PATH"))))
    checks.append(("Check 006: Shizuku rish Binary Available", Path(RISH_BIN).exists()))
    checks.append(("Check 007: Python3 Binary Available", shutil_which("python3")))
    checks.append(("Check 008: Node.js Binary Available", shutil_which("node")))
    checks.append(("Check 009: Bash Binary Available", shutil_which("bash")))
    checks.append(("Check 010: Zsh Binary Available", shutil_which("zsh")))
    
    # 2. System Tools & Utilities (Checks 11-30)
    tools = ["git", "gh", "curl", "grep", "sed", "awk", "find", "tar", "gzip", "ls", "cp", "mv", "rm", "mkdir", "chmod", "ps", "uptime", "df", "free", "date"]
    for idx, tool in enumerate(tools, 11):
        checks.append((f"Check {idx:03d}: Utility Binary '{tool}' Available", shutil_which(tool)))

    # 3. Android Device & Shizuku Connectivity (Checks 31-45)
    model = run_rish("getprop ro.product.model")
    checks.append(("Check 031: Shizuku rish Bridge Operational", bool(model)))
    checks.append(("Check 032: Device Model Matches SM-A176U", bool(model and model.upper() == "SM-A176U")))
    version = run_rish("getprop ro.build.version.release")
    checks.append(("Check 033: Android Version Matches Release 16", (version or "") == "16"))
    brand = run_rish("getprop ro.product.brand")
    checks.append(("Check 034: Device Brand Matches Samsung", "samsung" in (brand or "").lower()))
    dev_opts = run_rish("settings get global development_settings_enabled")
    checks.append(("Check 035: Developer Options Enabled", dev_opts == "1"))
    adb_state = run_rish("settings get global adb_enabled")
    checks.append(("Check 036: USB Debugging Enabled", adb_state == "1"))
    stay_awake = run_rish("settings get global stay_on_while_plugged_in")
    checks.append(("Check 037: Screen Stay Awake Enabled", stay_awake == "3"))
    wifi_scan = run_rish("settings get global wifi_scan_always_enabled")
    checks.append(("Check 038: WiFi Always Scanning Enabled", wifi_scan == "1"))
    mobile_data = run_rish("settings get global mobile_data_always_on")
    checks.append(("Check 039: Mobile Data Always On State", mobile_data == "1"))
    anim_scale = run_rish("settings get global animator_duration_scale")
    checks.append(("Check 040: Animator Duration Scale Optimized (0.5x)", anim_scale == "0.5"))
    trans_scale = run_rish("settings get global transition_animation_scale")
    checks.append(("Check 041: Transition Animation Scale Optimized (0.5x)", trans_scale == "0.5"))
    win_scale = run_rish("settings get global window_animation_scale")
    checks.append(("Check 042: Window Animation Scale Optimized (0.5x)", win_scale == "0.5"))
    qs_tiles = run_rish("settings get secure sysui_qs_tiles")
    checks.append(("Check 043: Quick Settings Tiles Active", bool(qs_tiles)))
    quickstar = run_rish("settings get global quickstar_qs_tile_layout_custom_matrix")
    checks.append(("Check 044: QuickStar Layout Matrix Queryable", quickstar is not None))
    if not model:
        checks[31:44] = [(label, "NOT_TESTED") for label, _ in checks[31:44]]
    checks.append(("Check 045: Termux CPU Wake Lock Functional", "NOT_TESTED"))

    # 4. Termux Configuration Files (Checks 46-55)
    term_prop = HOME / ".termux" / "termux.properties"
    checks.append(("Check 046: Termux Properties File Exists", term_prop.exists()))
    prop_text = read_text(term_prop)
    checks.append(("Check 047: Termux Char-based Input Fix Enforced", "enforce-char-based-input = true" in prop_text))
    checks.append(("Check 048: Termux Escape Back-Key Enforced", "back-key = escape" in prop_text))
    checks.append(("Check 049: Termux Extra-Keys Array Configured", "extra-keys =" in prop_text))
    bashrc = HOME / ".bashrc"
    checks.append(("Check 050: Bashrc Configuration File Exists", bashrc.exists()))
    bashrc_text = read_text(bashrc)
    checks.append(("Check 051: agy Alias Configured in Bashrc", "alias agy=" in bashrc_text))
    checks.append(("Check 052: rish-check Alias Configured in Bashrc", "alias rish-check=" in bashrc_text))
    checks.append(("Check 053: reload-keys Alias Configured in Bashrc", "alias reload-keys=" in bashrc_text))
    checks.append(("Check 054: josie Master Alias Configured in Bashrc", "alias josie=" in bashrc_text))
    checks.append(("Check 055: Termux Bin Directory Exists", (HOME / "bin").exists()))

    # 5. AST Syntax Analysis of JSI Python Scripts (Checks 56-120)
    py_files = sorted(glob.glob(os.path.join(JSI_DIR, "*.py")))
    for idx in range(56, 121):
        file_idx = idx - 56
        if file_idx < len(py_files):
            fpath = py_files[file_idx]
            fname = os.path.basename(fpath)
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    ast.parse(f.read(), filename=fname)
                checks.append((f"Check {idx:03d}: AST Syntax Compliance '{fname}'", True))
            except Exception:
                checks.append((f"Check {idx:03d}: AST Syntax Compliance '{fname}'", False))
        else:
            checks.append((f"Check {idx:03d}: Unused Python Syntax Slot", "SKIP"))

    # 6. Core JOSIE Engine Runtime Executions (Checks 121-135)
    core_modules = [
        "active_pulse_engine.py",
        "josie_qs_tile_matrix.py",
        "josie_agua_purification_engine.py",
        "josie_learning_matrix.py",
        "josie_system_maximizer.py",
        "josie_ai_matrix.py"
    ]
    for idx, mod in enumerate(core_modules, 121):
        # Launching arbitrary project code can change the device.
        checks.append((f"Check {idx:03d}: Runtime Verification '{mod}'", "NOT_TESTED"))

    for idx in range(127, 136):
        checks.append((f"Check {idx:03d}: Polyglot Engine Verification Slot", "NOT_TESTED"))

    # 7. Git Repository Integrity & Remote Sync (Checks 136-144)
    git_dir = JSI_DIR / ".git"
    checks.append(("Check 136: Git Repository Initialized", git_dir.exists()))
    status_ok, _ = run_cmd(["git", "--no-optional-locks", "-C", str(JSI_DIR), "status", "--porcelain"])
    checks.append(("Check 137: Git Status Queryable", status_ok))
    remote_ok, remote_out = run_cmd(["git", "-C", str(JSI_DIR), "remote", "-v"])
    checks.append(("Check 138: Git Remote Configured", remote_ok and "BossmanCryto/jsi" in remote_out))
    log_ok, _ = run_cmd(["git", "-C", str(JSI_DIR), "log", "-n", "1"])
    checks.append(("Check 139: Git Commit Log Valid", log_ok))
    josie_cli = JSI_DIR / "josie"
    checks.append(("Check 140: Master josie CLI Binary Exists", josie_cli.exists()))
    checks.append(("Check 141: Master josie CLI Executable Permission", os.access(josie_cli, os.X_OK)))
    bin_josie = HOME / "bin" / "josie"
    checks.append(("Check 142: Global ~/bin/josie Symlink Valid",
                   bin_josie.is_symlink() and bin_josie.is_file()))
    checks.append(("Check 143: Master josie CLI Execution", "NOT_TESTED"))
    rows = [(label, ("PASS" if result else "FAIL") if isinstance(result, bool) else result)
            for label, result in checks]
    return finalize(rows)


def finalize(rows):
    valid = len(rows) == 143 and all(
        label.startswith(f"Check {i:03d}: ") and value in {"PASS", "FAIL", "SKIP", "NOT_TESTED"}
        for i, (label, value) in enumerate(rows, 1)
    )
    return rows + [("Check 144: Slot numbering and status integrity", "PASS" if valid else "FAIL")]


def summarize(results):
    counts = Counter(status for _, status in results)
    executed = counts["PASS"] + counts["FAIL"]
    total = len(results)
    return {
        "timestamp": time.time(),
        "readable_time": time.ctime(),
        "target_device": "Samsung Galaxy A17 5G (SM-A176U, Android 16)",
        "total_slots": total,
        "total_checks_executed": executed,
        "total_checks_passed": counts["PASS"],
        "total_checks_failed": counts["FAIL"],
        "total_checks_skipped": counts["SKIP"],
        "total_checks_not_tested": counts["NOT_TESTED"],
        "pass_rate_percentage": round(counts["PASS"] * 100 / executed, 2) if executed else None,
        "coverage_percentage": round(executed * 100 / total, 2) if total else 0,
        "detailed_results": [{"check": label, "status": status} for label, status in results],
        "system_status": ("FAIL" if counts["FAIL"] else
                          "PASS" if executed == total == 144 else "INCOMPLETE"),
    }


def generate_matrix():
    matrix = summarize(perform_144_checks())
    TARGET_JSON.parent.mkdir(parents=True, exist_ok=True)
    TARGET_JSON.write_text(json.dumps(matrix, indent=2), encoding="utf8")
    return matrix


def main():
    matrix = generate_matrix()
    print("{system_status}  Executed {total_checks_executed}/{total_slots} "
          "({coverage_percentage}% coverage)".format(**matrix))
    print("Passed {total_checks_passed}  Failed {total_checks_failed}  "
          "Skipped {total_checks_skipped}  Untested {total_checks_not_tested}".format(**matrix))
    print(f"Report saved to {TARGET_JSON}")
    return {"PASS": 0, "FAIL": 1, "INCOMPLETE": 2}[matrix["system_status"]]


if __name__ == "__main__":
    raise SystemExit(main())
