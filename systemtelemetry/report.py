from __future__ import annotations

import ast
import csv
import json
from pathlib import Path

import plotly.graph_objects as go
from plotly.offline import plot

from .insights import compute_insights


def _read_csv(path: Path) -> dict:
    cols: dict[str, list[str]] = {}
    with path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            for k, v in r.items():
                cols.setdefault(k, []).append(v)
    return cols


def _num_list(xs):
    out = []
    for x in xs:
        try:
            out.append(float(x))
        except Exception:
            out.append(None)
    return out


def make_report(run_dir: Path, title: str = "FocusForge Report") -> Path:
    telemetry_csv = run_dir / "telemetry.csv"
    workloads_json = run_dir / "workloads.json"

    cols = _read_csv(telemetry_csv)
    t = _num_list(cols.get("t_s", []))

    def _load_workloads():
        if workloads_json.exists():
            try:
                return json.loads(workloads_json.read_text(encoding="utf-8"))
            except Exception:
                return []
        return []

    workloads = _load_workloads()

    def line(chart_title, ykey):
        y = _num_list(cols.get(ykey, []))
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=t, y=y, mode="lines", name=chart_title))
        fig.update_layout(
            title=chart_title,
            xaxis_title="Time (s)",
            yaxis_title=chart_title,
            margin=dict(l=40, r=20, t=50, b=40),
        )
        for w in workloads:
            s = w.get("start_t_s")
            e = w.get("end_t_s")
            name = w.get("name")
            if s is None or e is None:
                continue
            try:
                fig.add_vrect(
                    x0=float(s),
                    x1=float(e),
                    annotation_text=name,
                    annotation_position="top left",
                    fillcolor="rgba(22,93,255,0.08)",
                    line_width=0,
                )
            except Exception:
                pass
        return plot(fig, include_plotlyjs=False, output_type="div")

    def line_xy(chart_title, xs, ys, yaxis_title=None):
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", name=chart_title))
        fig.update_layout(
            title=chart_title,
            xaxis_title="Time (s)",
            yaxis_title=yaxis_title or chart_title,
            margin=dict(l=40, r=20, t=50, b=40),
        )
        for w in workloads:
            s = w.get("start_t_s")
            e = w.get("end_t_s")
            name = w.get("name")
            if s is None or e is None:
                continue
            try:
                fig.add_vrect(
                    x0=float(s),
                    x1=float(e),
                    annotation_text=name,
                    annotation_position="top left",
                    fillcolor="rgba(22,93,255,0.08)",
                    line_width=0,
                )
            except Exception:
                pass
        return plot(fig, include_plotlyjs=False, output_type="div")

    charts = []
    charts.append(line("CPU Freq MHz", "cpu_freq_mhz"))

    core_peak = []
    for s in cols.get("cpu_cores_json", []):
        if not s:
            core_peak.append(None)
            continue
        try:
            arr = ast.literal_eval(s)
            core_peak.append(max(arr) if isinstance(arr, list) and arr else None)
        except Exception:
            core_peak.append(None)

    if any(v is not None for v in core_peak):
        charts.append(line_xy("Peak Core %", t, core_peak, yaxis_title="Peak core %"))

    if any((v or "").strip() for v in cols.get("gpu_util", [])):
        charts.append(line("GPU Util %", "gpu_util"))
        charts.append(line("GPU Temp C", "gpu_temp"))
        charts.append(line("GPU Power W", "gpu_power_w"))
        charts.append(line("VRAM Used MB", "vram_used_mb"))

    insight_data = compute_insights(run_dir)

    if isinstance(insight_data, dict):
        insights = insight_data.get("lines", [])
        flow_score = insight_data.get("flow_score")
        flow_state = insight_data.get("flow_state") or ""
        study_score = insight_data.get("study_score")
        ram_peak = insight_data.get("ram_peak")
        cpu_peak = insight_data.get("cpu_peak")
    else:
        insights = insight_data
        flow_score = None
        flow_state = ""
        study_score = None
        ram_peak = None
        cpu_peak = None

    insight_html = "".join([f"<li>{s}</li>" for s in insights])

    ram_peak_disp = "n/a" if ram_peak is None else f"{ram_peak:.1f}%"
    cpu_peak_disp = "n/a" if cpu_peak is None else f"{cpu_peak:.1f}%"
    flow_score_disp = "n/a" if flow_score is None else f"{flow_score}/100"
    study_score_disp = "n/a" if study_score is None else f"{study_score}/100"

    rows_html = ""
    for r in workloads:
        cmd = r.get("command", "") or ""
        cmd_short = cmd[:80] + ("…" if len(cmd) > 80 else "")
        rows_html += f"""
          <tr>
            <td>{r.get("name","")}</td>
            <td><code>{cmd_short}</code></td>
            <td>{r.get("duration_s","")}</td>
            <td>{r.get("returncode","")}</td>
          </tr>
        """

    
    html = f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8"/>
  <title>{title}</title>

  <script src="https://cdn.plot.ly/plotly-2.27.0.min.js"></script>

  <script>
    async function fetchCSV() {{
      const res = await fetch("telemetry.csv?ts=" + Date.now());
      const text = await res.text();
      return text;
    }}

    function parseCSV(text) {{
      const lines = text.trim().split("\\n");
      const headers = lines[0].split(",");
      const rows = lines.slice(1).map(l => l.split(","));
      return {{ headers, rows }};
    }}

    function col(data, name) {{
      const idx = data.headers.indexOf(name);
      if (idx === -1) return [];
      return data.rows.map(r => {{
        const v = parseFloat(r[idx]);
        return isNaN(v) ? null : v;
      }});
    }}

    async function updateCharts() {{
      try {{
        const text = await fetchCSV();
        const data = parseCSV(text);

        const t = col(data, "t_s");
        const cpu = col(data, "cpu_pct");
        const ram = col(data, "ram_pct");

        Plotly.react(
          "cpu_chart",
          [{{x: t, y: cpu, mode: "lines", line: {{color: "#165DFF"}}}}],
          {{title:"CPU % (Live)", xaxis: {{title:"Time (s)"}}, yaxis: {{title:"CPU %"}}, margin:{{l:40,r:20,t:40,b:40}}}}
        );

        Plotly.react(
          "ram_chart",
          [{{x: t, y: ram, mode: "lines", line: {{color: "#FFCC00"}}}}],
          {{title:"RAM % (Live)", xaxis: {{title:"Time (s)"}}, yaxis: {{title:"RAM %"}}, margin:{{l:40,r:20,t:40,b:40}}}}
        );
      }} catch (e) {{
        console.error("Live update failed:", e);
      }}
    }}

    setInterval(updateCharts, 1000);
    window.addEventListener("load", updateCharts);
  </script>

  <style>
    :root {{
      --blue:#165DFF;
      --yellow:#FFCC00;
      --bg:#F6F9FF;
      --card:#FFFFFF;
      --text:#0F172A;
      --muted:#475569;
      --border:#E2E8F0;
    }}
    body {{
      margin:0;
      font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Arial;
      background: var(--bg);
      color: var(--text);
    }}
    .topbar {{
      padding: 18px 22px;
      background: linear-gradient(90deg, var(--blue), #0B3FBF);
      color: white;
      border-bottom: 4px solid var(--yellow);
    }}
    .wrap {{ max-width: 1100px; margin: 0 auto; padding: 18px; }}
    .grid {{
      display:grid;
      grid-template-columns: 1.2fr 0.8fr;
      gap: 14px;
      align-items: start;
    }}
    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 14px;
      box-shadow: 0 8px 24px rgba(15, 23, 42, 0.06);
    }}
    h2, h3 {{ margin: 0 0 10px 0; font-size: 16px; }}
    .muted {{ color: var(--muted); font-size: 13px; }}
    table {{ width:100%; border-collapse: collapse; font-size: 13px; }}
    th, td {{ border-bottom: 1px solid var(--border); padding: 8px; text-align:left; vertical-align: top; }}
    th {{ font-size: 12px; color: var(--muted); font-weight: 600; }}
    code {{ font-size: 12px; color: #0B3FBF; }}
    ul {{ margin: 8px 0 0 18px; }}
    .chart {{ margin-top: 12px; }}
    @media (max-width: 900px) {{
      .grid {{ grid-template-columns: 1fr; }}
    }}
    .footer {{
      padding: 18px;
      color: var(--muted);
      text-align:center;
      font-size: 12px;
    }}
    .kpis{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-top:12px}}
    .kpi{{background:#fff;border:1px solid #E2E8F0;border-radius:16px;padding:12px;box-shadow:0 8px 24px rgba(15,23,42,.06)}}
    .kpi .label{{font-size:12px;color:#64748B}}
    .kpi .value{{font-size:24px;font-weight:800;margin-top:4px;color:#0F172A}}
    .badge{{display:inline-block;font-size:12px;padding:4px 10px;border-radius:999px;background:#EEF2FF;color:#1D4ED8;border:1px solid #C7D2FE}}
    .badge.warn{{background:#FFF7ED;color:#9A3412;border-color:#FED7AA}}
    .badge.good{{background:#ECFDF5;color:#065F46;border-color:#A7F3D0}}
  </style>
</head>

<body>
  <div class="topbar">
    <div style="font-weight:700; font-size:18px;">Laptop Performance</div>
    <div style="opacity:.9; font-size:13px;">Clarity-first performance snapshots for study & creator sessions</div>
  </div>

  <div class="wrap">
    <div class="grid">
      <div class="card">
        <h2>Workloads</h2>
        <div class="muted">Run folder: <code>{run_dir.name}</code></div>
        <div style="margin-top:10px; overflow:auto;">
          <table>
            <thead>
              <tr><th>Name</th><th>Command</th><th>Duration (s)</th><th>Exit</th></tr>
            </thead>
            <tbody>{rows_html}</tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <h3>Session Summary</h3>
        <div class="kpis">
          <div class="kpi">
            <div class="label">Flow Stability</div>
            <div class="value">{flow_score_disp}</div>
            <span class="badge {"good" if (flow_score is not None and flow_score >= 80) else "warn"}">{flow_state}</span>
          </div>

          <div class="kpi">
            <div class="label">Study Score</div>
            <div class="value">{study_score_disp}</div>
          </div>

          <div class="kpi">
            <div class="label">RAM Peak</div>
            <div class="value">{ram_peak_disp}</div>
            <span class="badge {"warn" if (ram_peak is not None and ram_peak > 85) else "good"}">
              {"High" if (ram_peak is not None and ram_peak > 85) else "Normal"}
            </span>
          </div>
        </div>
        <div class="muted" style="margin-top:8px;">CPU Peak: <code>{cpu_peak_disp}</code></div>
      </div>

      <div class="card">
        <h2>Insights</h2>
        <div class="muted">Heuristic notes (not a profiler)</div>
        <ul>{insight_html}</ul>
      </div>
    </div>

    <div class="card" style="margin-top:14px;">
      <h2>Telemetry</h2>
      <div class="muted">Live CPU & RAM + static system charts</div>

      <!-- LIVE -->
      <div id="cpu_chart" class="chart"></div>
      <div id="ram_chart" class="chart"></div>

      <!-- STATIC -->
      {''.join([f'<div class="chart">{c}</div>' for c in charts])}
    </div>

    <div class="footer">
      Generated by FocusForge • Live charts require serving via <code>python -m http.server</code>
    </div>
  </div>
</body>
</html>
"""

    out = run_dir / "report.html"
    out.write_text(html, encoding="utf-8")
    return out