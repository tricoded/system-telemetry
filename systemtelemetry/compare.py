from __future__ import annotations
import csv, json
from pathlib import Path

def _to_float(x):
    try: return float(x)
    except: return None

def _read_cols(csv_path: Path):
    cols = {}
    with csv_path.open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            for k,v in r.items():
                cols.setdefault(k, []).append(v)
    return cols

def _avg(vals):
    vals = [v for v in vals if v is not None]
    return sum(vals)/len(vals) if vals else None

def _max(vals):
    vals = [v for v in vals if v is not None]
    return max(vals) if vals else None

def _summarize(run_dir: Path):
    cols = _read_cols(run_dir / "telemetry.csv")
    cpu = [_to_float(x) for x in cols.get("cpu_pct", [])]
    ram = [_to_float(x) for x in cols.get("ram_pct", [])]

    w = json.loads((run_dir / "workloads.json").read_text(encoding="utf-8"))
    total_dur = sum((r.get("duration_s") or 0) for r in w)

    return {
        "run": run_dir.name,
        "cpu_avg": _avg(cpu),
        "cpu_max": _max(cpu),
        "ram_avg": _avg(ram),
        "ram_max": _max(ram),
        "workload_total_s": total_dur,
        "workloads": [(r["name"], r.get("duration_s"), r.get("returncode")) for r in w],
    }

def make_compare(run_a: Path, run_b: Path, out_html: Path):
    A = _summarize(run_a)
    B = _summarize(run_b)

    def delta(a, b):
        if a is None or b is None: return "n/a"
        d = b - a
        pct = (d / a * 100.0) if a not in (0, None) else None
        if pct is None: return f"{d:+.2f}"
        return f"{d:+.2f} ({pct:+.1f}%)"

    rows = f"""
    <tr><th>Metric</th><th>{A['run']}</th><th>{B['run']}</th><th>Δ (B-A)</th></tr>
    <tr><td>CPU avg (%)</td><td>{A['cpu_avg']:.2f}</td><td>{B['cpu_avg']:.2f}</td><td>{delta(A['cpu_avg'], B['cpu_avg'])}</td></tr>
    <tr><td>CPU max (%)</td><td>{A['cpu_max']:.2f}</td><td>{B['cpu_max']:.2f}</td><td>{delta(A['cpu_max'], B['cpu_max'])}</td></tr>
    <tr><td>RAM avg (%)</td><td>{A['ram_avg']:.2f}</td><td>{B['ram_avg']:.2f}</td><td>{delta(A['ram_avg'], B['ram_avg'])}</td></tr>
    <tr><td>RAM max (%)</td><td>{A['ram_max']:.2f}</td><td>{B['ram_max']:.2f}</td><td>{delta(A['ram_max'], B['ram_max'])}</td></tr>
    <tr><td>Total workload time (s)</td><td>{A['workload_total_s']:.2f}</td><td>{B['workload_total_s']:.2f}</td><td>{delta(A['workload_total_s'], B['workload_total_s'])}</td></tr>
    """

    def wtable(title, items):
        trs = "".join([f"<tr><td>{n}</td><td>{d}</td><td>{c}</td></tr>" for n,d,c in items])
        return f"""
        <div class="card">
          <h3>{title}</h3>
          <table><tr><th>Name</th><th>Duration(s)</th><th>Exit</th></tr>{trs}</table>
        </div>
        """

    html = f"""<!doctype html>
<html><head><meta charset="utf-8"/>
<title>FocusForge Compare</title>
<style>
body{{font-family:system-ui; background:#F6F9FF; margin:0; color:#0F172A}}
.top{{padding:16px 18px; background:linear-gradient(90deg,#165DFF,#0B3FBF); color:white; border-bottom:4px solid #FFCC00}}
.wrap{{max-width:1100px;margin:0 auto;padding:18px}}
.card{{background:white;border:1px solid #E2E8F0;border-radius:16px;padding:14px;box-shadow:0 8px 24px rgba(15,23,42,.06); margin-bottom:14px}}
table{{width:100%; border-collapse:collapse; font-size:13px}}
th,td{{border-bottom:1px solid #E2E8F0; padding:8px; text-align:left; vertical-align:top}}
th{{color:#475569; font-size:12px}}
</style></head>
<body>
<div class="top"><div style="font-weight:700;font-size:18px;">FocusForge Compare</div>
<div style="opacity:.9;font-size:13px;">Regression-style run-to-run comparison</div></div>
<div class="wrap">
  <div class="card">
    <h3>Summary</h3>
    <table>{rows}</table>
  </div>
  {wtable(A['run'], A['workloads'])}
  {wtable(B['run'], B['workloads'])}
</div>
</body></html>"""

    out_html.write_text(html, encoding="utf-8")
    return out_html