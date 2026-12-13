"""Local JOSIE observations. No remote calls or model updates."""
from datetime import datetime, timezone
import json
import os
import stat
import tempfile
from pathlib import Path

LEGACY = "Physical + Digital = Human (P+D=H)"


def count_utilities(folder, ledger):
    # Preserve first-run setup. A missing source after setup is a failed scan.
    if not ledger.exists() and not ledger.is_symlink():
        folder.mkdir(exist_ok=True)
    return count_files(folder)


def count_files(folder, pattern="*", exclude=()):
    # An unreadable directory must not be mistaken for an empty one.
    return sum(1 for path in folder.iterdir()
               if path.name not in exclude and path.match(pattern)
               and stat.S_ISREG(path.lstat().st_mode))


def record(path, name, counts):
    """Serialize writers on POSIX so the two scripts cannot drop each other's reports."""
    path = Path(path)
    if os.name != "posix":
        return _update(path, name, counts)
    import fcntl
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX)
        return _update(path, name, counts)
    finally:
        os.close(directory)


def _update(path, name, counts):
    """Compare successful observations of the same kind and preserve old records."""
    if path.is_symlink():
        raise ValueError("Refusing to replace a linked ledger")
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        state = {}
    if not isinstance(state, dict):
        raise ValueError("Expected a JSON object in the ledger")
    reports = state.setdefault("local_reports", {})
    if not isinstance(reports, dict):
        raise ValueError("Invalid local_reports")
    previous = reports.get(name, {})
    if not isinstance(previous, dict):
        raise ValueError("Invalid previous report")
    prior = previous.get("counts", {})
    if not isinstance(prior, dict):
        raise ValueError("Invalid previous counts")
    delta = {key: value - prior[key] if type(prior.get(key)) is int else None
             for key, value in counts.items()}
    report = {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "historical_architecture": LEGACY,
        "status": "local_inventory_only",
        "counts": counts,
        "delta": delta,
        "gem_sync": "not_attempted",
        "model_update": "not_attempted",
    }
    reports[name] = report
    # A failed write must not truncate an existing ledger.
    temp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                      delete=False)
    try:
        with temp:
            json.dump(state, temp, indent=2, allow_nan=False)
            temp.write("\n")
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)
    return report


def run(path, name, inventory):
    try:
        report = record(path, name, inventory())
    except (ValueError, OSError) as exc:
        print(f"Local inventory failed ({type(exc).__name__}). No report saved.")
        return 1
    print("Local inventory saved.")
    for key, value in report["counts"].items():
        change = report["delta"][key]
        note = "baseline" if change is None else f"change {change:+d}"
        print(f"{key.replace('_', ' ').capitalize()}: {value} ({note})")
    print("Gem sync: not attempted. Model update: not attempted.")
    return 0
