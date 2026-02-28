from __future__ import annotations
import time
from pathlib import Path
from .telemetry import TelemetrySampler, TelemetryConfig
from .util import run_cmd_capture, write_json, ensure_dir

def run_workloads(run_dir: Path, workloads: list[dict], sample_interval_s: float = 0.5) -> dict:
    ensure_dir(run_dir)
    telemetry_csv = run_dir / "telemetry.csv"

    sampler = TelemetrySampler(telemetry_csv, TelemetryConfig(sample_interval_s=sample_interval_s))
    t0 = time.time()
    sampler.start()

    results = []
    timeline = [] 
    try:
        for w in workloads:
            name = w.get("name", "unnamed")
            cmd = w["command"]

            ws = time.time()
            timeline.append({"name": name, "event": "start", "t_s": round(ws - t0, 3)})

            r = run_cmd_capture(cmd)

            we = time.time()
            timeline.append({"name": name, "event": "end", "t_s": round(we - t0, 3)})

            r["name"] = name
            r["command"] = cmd
            r["start_t_s"] = round(ws - t0, 3)
            r["end_t_s"] = round(we - t0, 3)
            results.append(r)
    finally:
        sampler.stop()

    write_json(run_dir / "workloads.json", results)
    write_json(run_dir / "timeline.json", timeline)

    return {
        "telemetry_csv": str(telemetry_csv),
        "workloads": results,
        "timeline": timeline,
    }