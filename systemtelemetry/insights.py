from __future__ import annotations
import csv, json, statistics
from pathlib import Path

def _to_float(x):
    try:
        return float(x)
    except Exception:
        return None

def _avg(vals):
    vals = [v for v in vals if v is not None]
    return sum(vals) / len(vals) if vals else None

def _max(vals):
    vals = [v for v in vals if v is not None]
    return max(vals) if vals else None

def _min(vals):
    vals = [v for v in vals if v is not None]
    return min(vals) if vals else None

def _stdev(vals):
    vals = [v for v in vals if v is not None]
    if len(vals) < 2:
        return None
    return statistics.stdev(vals)

def _load_rows(telemetry_csv: Path):
    rows = []
    with telemetry_csv.open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append(r)
    return rows

def _slice_phase(rows, start_s, end_s):
    out = []
    for r in rows:
        t = _to_float(r.get("t_s"))
        if t is None:
            continue
        if start_s <= t <= end_s:
            out.append(r)
    return out

def _parse_json_list(s: str | None):
    if not s:
        return None
    try:
        v = json.loads(s)
        return v
    except Exception:
        return None

def compute_insights(run_dir: Path) -> dict:
    telemetry_csv = run_dir / "telemetry.csv"
    rows = _load_rows(telemetry_csv)

    if not rows:
        return {
            "lines": ["No telemetry captured."],
            "flow_score": None,
            "flow_state": "n/a",
            "study_score": None,
            "ram_peak": None,
            "cpu_peak": None,
            "spike_count": 0,
            "spike_events": [],
            "recommendations": [],
        }

    cpu = [_to_float(r.get("cpu_pct")) for r in rows]
    ram = [_to_float(r.get("ram_pct")) for r in rows]
    t_s = [_to_float(r.get("t_s")) for r in rows]

    gpu_present = any((r.get("gpu_present") == "True") for r in rows)

    cpu_avg, cpu_max = _avg(cpu), _max(cpu)
    ram_avg, ram_max = _avg(ram), _max(ram)
    cpu_sd = _stdev(cpu)

    cpu_freq = [_to_float(r.get("cpu_freq_mhz")) for r in rows]
    cpu_fmax = [_to_float(r.get("cpu_freq_max_mhz")) for r in rows]
    freq_avg, freq_min = _avg(cpu_freq), _min(cpu_freq)
    fmax_avg = _avg(cpu_fmax)

    # Core imbalance: use cpu_cores_json (JSON list of per-core %)
    peak_cores = []
    for r in rows:
        cores = _parse_json_list(r.get("cpu_cores_json"))
        if isinstance(cores, list) and cores:
            # cores should already be floats
            m = None
            for x in cores:
                try:
                    xf = float(x)
                except Exception:
                    continue
                m = xf if m is None else max(m, xf)
            if m is not None:
                peak_cores.append(m)

    peak_core_avg = _avg(peak_cores)

    out_lines = []

    # ------------------------------
    # Global System Observations
    # ------------------------------
    if not gpu_present:
        out_lines.append("NVIDIA telemetry not found (nvidia-smi unavailable). CPU/RAM telemetry still captured.")

    if ram_max is not None and ram_max > 85:
        out_lines.append("High RAM usage (>85%) observed: may cause paging and slowdowns during longer sessions.")

    if cpu_max is not None and cpu_max > 85:
        out_lines.append("High CPU spikes (>85%) observed: likely CPU-bound bursts during workload phases.")

    # ------------------------------
    # Stability (Noise)
    # ------------------------------
    if cpu_sd is not None and cpu_avg is not None:
        ratio = cpu_sd / max(cpu_avg, 1e-6)
        if ratio > 1.0:
            out_lines.append("CPU stability: noisy (large variability). Background processes may be influencing results.")
        else:
            out_lines.append("CPU stability: reasonable. Variability looks consistent with workload phases.")

    # ------------------------------
    # Distraction Spike Detection + events
    # ------------------------------
    spike_threshold = 30.0
    spike_events = []
    spike_count = 0

    for i in range(1, len(cpu)):
        if cpu[i] is None or cpu[i - 1] is None:
            continue
        jump = cpu[i] - cpu[i - 1]
        if jump > spike_threshold:
            spike_count += 1
            # capture top processes at this moment
            top_cpu = _parse_json_list(rows[i].get("top_cpu_procs_json")) or []
            spike_events.append({
                "t_s": t_s[i],
                "jump": round(jump, 1),
                "cpu_now": cpu[i],
                "top_cpu": top_cpu[:5],
            })

    if spike_count > 5:
        out_lines.append(f"Distraction spikes detected: {spike_count} abrupt CPU jumps. Background processes may be interrupting flow.")
    elif spike_count > 0:
        out_lines.append(f"Minor distraction spikes detected: {spike_count}.")

    # ------------------------------
    # Throttling Analysis
    # ------------------------------
    throttle_suspected = False

    if freq_avg is not None:
        out_lines.append(f"CPU frequency: avg ~{freq_avg:.0f} MHz (min ~{(freq_min or freq_avg):.0f} MHz).")

    if fmax_avg is not None and freq_min is not None and cpu_avg is not None:
        if cpu_avg > 20 and freq_min < 0.70 * fmax_avg:
            throttle_suspected = True
            out_lines.append("CPU throttling suspected: frequency dropped >30% below max while CPU was active (power/thermal limits possible).")

    # ------------------------------
    # Core Imbalance Detection
    # ------------------------------
    if peak_core_avg is not None and cpu_avg is not None:
        if peak_core_avg > 70 and cpu_avg < 60:
            out_lines.append("Core imbalance detected: one core frequently much busier than overall CPU → workload likely single-threaded or has a hotspot.")

    # ------------------------------
    # Flow Stability Index
    # ------------------------------
    flow_score = 100

    if throttle_suspected:
        flow_score -= 10

    if ram_max is not None and ram_max > 85:
        flow_score -= 15

    if cpu_sd is not None and cpu_avg is not None and cpu_avg > 0:
        if (cpu_sd / cpu_avg) > 0.8:
            flow_score -= 20

    flow_score -= min(spike_count * 2, 20)

    if flow_score < 60:
        flow_state = "Cognitive Friction Detected"
    elif flow_score < 80:
        flow_state = "Distracted Risk"
    else:
        flow_state = "Deep Focus Ready"

    out_lines.append(f"Flow Stability Index: {flow_score}/100 → {flow_state}.")

    # ------------------------------
    # Study Session Score
    # ------------------------------
    study_score = 100
    if ram_max is not None and ram_max > 90:
        study_score -= 25
    elif ram_max is not None and ram_max > 80:
        study_score -= 10
    if cpu_max is not None and cpu_max > 95:
        study_score -= 10

    if study_score < 60:
        out_lines.append(f"Study Session Score: {study_score}/100 → Heavy memory pressure may impact focus and multitasking.")
    elif study_score < 80:
        out_lines.append(f"Study Session Score: {study_score}/100 → Moderate system pressure.")
    else:
        out_lines.append(f"Study Session Score: {study_score}/100 → System stable for focused work.")

    # ------------------------------
    # Phase Analysis
    # ------------------------------
    wl = run_dir / "workloads.json"
    if wl.exists():
        workloads = json.loads(wl.read_text(encoding="utf-8"))
        for w in workloads:
            s = w.get("start_t_s")
            e = w.get("end_t_s")
            name = w.get("name", "phase")
            if s is None or e is None:
                continue
            phase_rows = _slice_phase(rows, float(s), float(e))
            pcpu = [_to_float(r.get("cpu_pct")) for r in phase_rows]
            pram = [_to_float(r.get("ram_pct")) for r in phase_rows]
            pcpu_avg = _avg(pcpu)
            pram_max = _max(pram)
            if pcpu_avg is not None:
                out_lines.append(f"Phase '{name}': avg CPU ~{pcpu_avg:.1f}% (duration ~{(float(e)-float(s)):.1f}s).")
            if pram_max is not None and pram_max > 85:
                out_lines.append(f"Phase '{name}': RAM peak ~{pram_max:.1f}% → memory pressure during this phase.")

    # ------------------------------
    # Dominant bottleneck + recommendations
    # ------------------------------
    out_lines.append("Tip: run the same workload 3 times and compare variability to judge stability and background noise.")

    if ram_max is not None and ram_max > 90:
        out_lines.append("Dominant Bottleneck: Memory-bound (insufficient headroom).")
    elif cpu_max is not None and cpu_max > 80:
        out_lines.append("Dominant Bottleneck: CPU-bound workload.")
    elif spike_count > 5:
        out_lines.append("Dominant Bottleneck: Background interruption instability.")
    else:
        out_lines.append("Dominant Bottleneck: No major constraint detected.")

    recommendations = []
    if ram_max is not None and ram_max > 85:
        recommendations.append("Close heavy tabs/apps (Chrome, Discord, video calls) before long study sessions.")
        recommendations.append("Restart browser to reduce accumulated RAM and tab bloat.")
    if spike_count > 5:
        recommendations.append("Pause background sync (Drive/OneDrive), auto-updaters, or antivirus scans during focus blocks.")
        recommendations.append("Use a 25–45 min focus window, then cooldown, and re-check spikes.")
    if peak_core_avg is not None and peak_core_avg > 70 and (cpu_avg or 0) < 60:
        recommendations.append("If one core is hot (single-thread), reduce multitasking and close background apps to prevent contention.")

    return {
        "lines": out_lines,
        "flow_score": flow_score,
        "flow_state": flow_state,
        "study_score": study_score,
        "ram_peak": ram_max,
        "cpu_peak": cpu_max,
        "spike_count": spike_count,
        "spike_events": spike_events,
        "recommendations": recommendations,
    }