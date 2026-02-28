USAGE

1. Run workload session
python -m focusforge.cli run \
  --workloads workloads.example.yaml \
  --tag my_run \
  --interval 0.25 \
  --report

2. Generate report from existing run folder
python -m focusforge.cli report results/<run_folder>

3. Compare two runs
python -m focusforge.cli compare \
  results/runA \
  results/runB \
  --out compare.html

4. Live dashboard
python -m focusforge.cli live \
  --workloads workloads.example.yaml \
  --tag live \
  --interval 0.25 \
  --port 5501 \
  --report

Metrics Collected
- CPU total usage (%)
- RAM usage (%)
- CPU frequency (current / min / max)
- Per-core CPU usage
- Top CPU processes
- Top memory processes
- NVIDIA GPU utilization, temperature, power, clocks, VRAM (if available)

Notes
- Sampling interval controls telemetry resolution.
- Short intervals (<0.25s) increase overhead.
- Live dashboard requires serving over HTTP (handled automatically by live).
- Static report.html does not update after the run finishes.