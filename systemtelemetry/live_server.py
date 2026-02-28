from __future__ import annotations
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HTML = """<!doctype html>
<html>
<head>
<meta charset="utf-8"/>
<title>FocusForge Live</title>
<script src="https://cdn.plot.ly/plotly-2.27.0.min.js"></script>
<style>
body{font-family:system-ui;background:#F6F9FF;margin:0;color:#0F172A}
.top{padding:16px 18px;background:linear-gradient(90deg,#165DFF,#0B3FBF);color:#fff;border-bottom:4px solid #FFCC00}
.wrap{max-width:1100px;margin:0 auto;padding:18px}
.card{background:#fff;border:1px solid #E2E8F0;border-radius:16px;padding:14px;box-shadow:0 8px 24px rgba(15,23,42,.06)}
.small{opacity:.9;font-size:13px}
</style>
</head>
<body>
<div class="top">
  <div style="font-weight:700;font-size:18px;">FocusForge Live</div>
  <div class="small">Real-time telemetry (CPU/RAM + optional GPU)</div>
</div>
<div class="wrap">
  <div class="card">
    <div id="cpu" style="height:340px;"></div>
    <div id="ram" style="height:340px;margin-top:12px;"></div>
  </div>
</div>
<script>
let cpuInit=false, ramInit=false;

async function tick(){
  const r = await fetch('/data');
  const d = await r.json();
  const t = d.t, cpu = d.cpu, ram = d.ram;

  if(!cpuInit){
    Plotly.newPlot('cpu', [{x:t,y:cpu,mode:'lines',name:'CPU %'}],
      {title:'CPU %', xaxis:{title:'Time (s)'}, yaxis:{title:'CPU %'}, margin:{l:40,r:20,t:50,b:40}});
    cpuInit=true;
  } else {
    Plotly.react('cpu', [{x:t,y:cpu,mode:'lines',name:'CPU %'}],
      {title:'CPU %', xaxis:{title:'Time (s)'}, yaxis:{title:'CPU %'}, margin:{l:40,r:20,t:50,b:40}});
  }

  if(!ramInit){
    Plotly.newPlot('ram', [{x:t,y:ram,mode:'lines',name:'RAM %'}],
      {title:'RAM %', xaxis:{title:'Time (s)'}, yaxis:{title:'RAM %'}, margin:{l:40,r:20,t:50,b:40}});
    ramInit=true;
  } else {
    Plotly.react('ram', [{x:t,y:ram,mode:'lines',name:'RAM %'}],
      {title:'RAM %', xaxis:{title:'Time (s)'}, yaxis:{title:'RAM %'}, margin:{l:40,r:20,t:50,b:40}});
  }
}
setInterval(tick, 750);
tick();
</script>
</body>
</html>
"""

def serve_live(run_dir: Path, host="127.0.0.1", port=5501, tail_n=240):
    telemetry = run_dir / "telemetry.csv"

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                return self._send(200, HTML.encode("utf-8"), "text/html; charset=utf-8")

            if self.path.startswith("/data"):
                if not telemetry.exists():
                    payload = {"t": [], "cpu": [], "ram": []}
                    return self._send(200, json.dumps(payload).encode("utf-8"), "application/json")

                lines = telemetry.read_text(encoding="utf-8").splitlines()
                if len(lines) <= 1:
                    payload = {"t": [], "cpu": [], "ram": []}
                    return self._send(200, json.dumps(payload).encode("utf-8"), "application/json")

                header = lines[0].split(",")
                data = lines[1:][-tail_n:]

                t_idx = header.index("t_s")
                c_idx = header.index("cpu_pct")
                r_idx = header.index("ram_pct")

                t, cpu, ram = [], [], []
                for ln in data:
                    parts = ln.split(",")
                    try:
                        t.append(float(parts[t_idx]))
                        cpu.append(float(parts[c_idx]))
                        ram.append(float(parts[r_idx]))
                    except:
                        pass

                payload = {"t": t, "cpu": cpu, "ram": ram}
                return self._send(200, json.dumps(payload).encode("utf-8"), "application/json")

            return self._send(404, b"not found", "text/plain")

        def log_message(self, *args, **kwargs):
            return

    httpd = HTTPServer((host, port), Handler)
    return httpd