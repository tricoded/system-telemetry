from __future__ import annotations
import json, os, platform, subprocess, time
from datetime import datetime
from pathlib import Path

def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")

def ensure_dir(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p

def write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, indent=2), encoding="utf-8")

def run_cmd_capture(cmd: str, timeout_s: int | None = None) -> dict:
    t0 = time.time()
    try:
        cp = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
        ok = (cp.returncode == 0)
        return {
            "ok": ok,
            "returncode": cp.returncode,
            "stdout": cp.stdout,
            "stderr": cp.stderr,
            "duration_s": round(time.time() - t0, 3),
        }
    except subprocess.TimeoutExpired as e:
        return {
            "ok": False,
            "returncode": -999,
            "stdout": (e.stdout or ""),
            "stderr": f"TIMEOUT after {timeout_s}s\n" + (e.stderr or ""),
            "duration_s": round(time.time() - t0, 3),
        }

def system_fingerprint() -> dict:
    return {
        "os": platform.platform(),
        "python": platform.python_version(),
        "machine": platform.machine(),
        "processor": platform.processor(),
    }

def has_nvidia_smi() -> bool:
    try:
        cp = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True)
        return cp.returncode == 0
    except Exception:
        return False