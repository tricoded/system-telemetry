from __future__ import annotations
import argparse, webbrowser, threading, time
from pathlib import Path
import yaml

from .runner import run_workloads
from .report import make_report
from .compare import make_compare
from .live_server import serve_live
from .util import now_stamp, ensure_dir, write_json, system_fingerprint

def cmd_run(args):
    cfg = yaml.safe_load(Path(args.workloads).read_text(encoding="utf-8"))
    workloads = cfg.get("workloads", [])
    tag = args.tag or "run"
    run_dir = Path(args.outdir) / f"{now_stamp()}_{tag}"
    ensure_dir(run_dir)

    write_json(run_dir / "system.json", system_fingerprint())
    write_json(run_dir / "run_meta.json", {
        "tag": tag,
        "sample_interval_s": args.interval,
        "workloads_file": args.workloads,
    })

    out = run_workloads(run_dir, workloads, sample_interval_s=args.interval)
    print(f"[FocusForge] Run saved to: {run_dir}")
    print(f"[FocusForge] Telemetry: {out['telemetry_csv']}")

    if args.report:
        report_path = make_report(run_dir)
        print(f"[FocusForge] Report: {report_path}")

def cmd_report(args):
    run_dir = Path(args.run_dir)
    report_path = make_report(run_dir)
    print(f"[FocusForge] Report: {report_path}")

def cmd_compare(args):
    run_a = Path(args.run_a)
    run_b = Path(args.run_b)
    out = Path(args.out or "compare.html")
    out_path = make_compare(run_a, run_b, out)
    print(f"[FocusForge] Compare report: {out_path}")
    # open in browser
    webbrowser.open(out_path.resolve().as_uri())

def cmd_live(args):
    cfg = yaml.safe_load(Path(args.workloads).read_text(encoding="utf-8"))
    workloads = cfg.get("workloads", [])
    tag = args.tag or "live"
    run_dir = Path(args.outdir) / f"{now_stamp()}_{tag}"
    ensure_dir(run_dir)

    write_json(run_dir / "system.json", system_fingerprint())
    write_json(run_dir / "run_meta.json", {
        "tag": tag,
        "sample_interval_s": args.interval,
        "workloads_file": args.workloads,
        "mode": "live",
    })

    httpd = serve_live(run_dir, host="127.0.0.1", port=args.port)
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()

    url = f"http://127.0.0.1:{args.port}/"
    print(f"[FocusForge] Live dashboard: {url}")
    webbrowser.open(url)

    # run workloads while server serves telemetry
    out = run_workloads(run_dir, workloads, sample_interval_s=args.interval)
    print(f"[FocusForge] Run saved to: {run_dir}")
    print(f"[FocusForge] Telemetry: {out['telemetry_csv']}")

    if args.report:
        report_path = make_report(run_dir)
        print(f"[FocusForge] Report: {report_path}")

    # keep server alive a bit for you to view final state
    print("[FocusForge] Live server will stay up for 20s...")
    time.sleep(20)
    httpd.shutdown()

def main():
    p = argparse.ArgumentParser(prog="focusforge")
    sub = p.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("run", help="run workloads + collect telemetry")
    pr.add_argument("--workloads", required=True, help="YAML file")
    pr.add_argument("--outdir", default="results", help="output directory")
    pr.add_argument("--tag", default="", help="tag to identify run")
    pr.add_argument("--interval", type=float, default=0.5, help="telemetry sample interval seconds")
    pr.add_argument("--report", action="store_true", help="generate report after run")
    pr.set_defaults(func=cmd_run)

    pp = sub.add_parser("report", help="generate HTML report from run folder")
    pp.add_argument("run_dir", help="run folder (contains telemetry.csv)")
    pp.set_defaults(func=cmd_report)

    pc = sub.add_parser("compare", help="compare two runs and generate a regression-style report")
    pc.add_argument("run_a", help="path to run folder A")
    pc.add_argument("run_b", help="path to run folder B")
    pc.add_argument("--out", default="compare.html", help="output html file")
    pc.set_defaults(func=cmd_compare)

    pl = sub.add_parser("live", help="live dashboard while running workloads")
    pl.add_argument("--workloads", required=True, help="YAML file")
    pl.add_argument("--outdir", default="results", help="output directory")
    pl.add_argument("--tag", default="", help="tag to identify run")
    pl.add_argument("--interval", type=float, default=0.5, help="telemetry sample interval seconds")
    pl.add_argument("--port", type=int, default=5501, help="port for live dashboard")
    pl.add_argument("--report", action="store_true", help="generate report after run")
    pl.set_defaults(func=cmd_live)

    args = p.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()