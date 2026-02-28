from __future__ import annotations
import json
import csv, subprocess, threading, time
from dataclasses import dataclass
from pathlib import Path
import psutil
from .util import has_nvidia_smi

GPU_QUERY = "utilization.gpu,temperature.gpu,power.draw,clocks.sm,memory.used,memory.total"
GPU_CMD = ["nvidia-smi", f"--query-gpu={GPU_QUERY}", "--format=csv,noheader,nounits"]

@dataclass
class TelemetryConfig:
    sample_interval_s: float = 0.5

class TelemetrySampler:
    def __init__(self, out_csv: Path, cfg: TelemetryConfig):
        self.out_csv = out_csv
        self.cfg = cfg
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._gpu_ok = has_nvidia_smi()

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    def _read_gpu(self) -> dict:
        if not self._gpu_ok:
            return {"gpu_present": False}
        try:
            cp = subprocess.run(GPU_CMD, capture_output=True, text=True)
            if cp.returncode != 0 or not cp.stdout.strip():
                return {"gpu_present": False}

            line = cp.stdout.strip().splitlines()[0]
            vals = [v.strip() for v in line.split(",")]
            keys = ["gpu_util", "gpu_temp", "gpu_power_w", "gpu_sm_clock_mhz", "vram_used_mb", "vram_total_mb"]
            data = dict(zip(keys, vals))
            data["gpu_present"] = True
            return data
        except Exception:
            return {"gpu_present": False}

    def _safe_cpu_freq_mhz(self):
        try:
            f = psutil.cpu_freq()
            return (f.current, f.min, f.max) if f else (None, None, None)
        except Exception:
            return (None, None, None)

    def _safe_per_core_cpu(self):
        try:
            return psutil.cpu_percent(interval=None, percpu=True)
        except Exception:
            return []

    # ---------- Processes ----------
    def _safe_top_processes(self, limit=5):
        cpu_list = []
        mem_list = []

        try:
            for p in psutil.process_iter(["pid", "name", "memory_info"]):
                try:
                    cpu = p.cpu_percent(interval=None)
                    mem = (
                        p.info["memory_info"].rss / (1024 * 1024)
                        if p.info.get("memory_info") else 0.0
                    )
                    name = p.info.get("name") or "unknown"
                    pid = p.info.get("pid")

                    cpu_list.append({"name": name, "pid": pid, "cpu_pct": float(cpu)})
                    mem_list.append({"name": name, "pid": pid, "mem_mb": float(mem)})
                except Exception:
                    continue
        except Exception:
            return [], []

        top_cpu = sorted(cpu_list, key=lambda x: x["cpu_pct"], reverse=True)[:limit]
        top_mem = sorted(mem_list, key=lambda x: x["mem_mb"], reverse=True)[:limit]
        return top_cpu, top_mem

    def _prime_process_cpu(self):
        try:
            for p in psutil.process_iter():
                try:
                    p.cpu_percent(interval=None)
                except Exception:
                    pass
        except Exception:
            pass

    def _run(self):
        base_fields = [
            "t_s",
            "cpu_pct",
            "ram_pct",
            "cpu_freq_mhz",
            "cpu_freq_min_mhz",
            "cpu_freq_max_mhz",
            "cpu_cores_json",
            "gpu_present",
            "gpu_util",
            "gpu_temp",
            "gpu_power_w",
            "gpu_sm_clock_mhz",
            "vram_used_mb",
            "vram_total_mb",
            "top_cpu_procs_json",
            "top_mem_procs_json",
        ]

        with self.out_csv.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=base_fields)
            writer.writeheader()

            t0 = time.time()

            psutil.cpu_percent(interval=None)
            self._prime_process_cpu()

            while not self._stop.is_set():
                cores = self._safe_per_core_cpu()
                cur, fmin, fmax = self._safe_cpu_freq_mhz()
                top_cpu, top_mem = self._safe_top_processes(limit=5)

                row = {
                    "t_s": round(time.time() - t0, 3),
                    "cpu_pct": psutil.cpu_percent(interval=None),
                    "ram_pct": psutil.virtual_memory().percent,
                    "cpu_freq_mhz": "" if cur is None else round(cur, 1),
                    "cpu_freq_min_mhz": "" if fmin is None else round(fmin, 1),
                    "cpu_freq_max_mhz": "" if fmax is None else round(fmax, 1),

                    "cpu_cores_json": "" if not cores else json.dumps([round(x, 1) for x in cores]),

                    "top_cpu_procs_json": json.dumps(top_cpu),
                    "top_mem_procs_json": json.dumps(top_mem),
                }

                row.update(self._read_gpu())

                for k in ["gpu_util","gpu_temp","gpu_power_w","gpu_sm_clock_mhz","vram_used_mb","vram_total_mb"]:
                    row.setdefault(k, "")

                writer.writerow(row)
                f.flush()
                time.sleep(self.cfg.sample_interval_s)