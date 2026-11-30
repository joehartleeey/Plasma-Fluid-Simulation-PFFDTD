
"""Generate plots from a PFFDTD plasma-frequency sweep array job.

Scans a results directory for per-task output directories produced by the
array-job slurm script (results/<jobid>_<taskid>_fp<tag>/data.vc), computes
the impedance spectrum for each run, and saves:

  - one time-domain (V/I) figure per run
  - one impedance (|Z| and phase) figure per run
  - one combined figure with all impedance spectra

Headless: figures are only saved to disk, never displayed.

Usage:
    python visualization/plot_array_sweep.py --results results --out plots_sweep
"""

import argparse
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from visualization.pffdtd_loader import load_voltage_current
from visualization.utils import compute_dtft, compute_impedance

VC_FILENAME = "data.vc"
RUN_DIR_RE = re.compile(r"^(?P<job>\d+)_(?P<task>\d+)_fp(?P<fp>.+)$")


def find_run_dirs(results_dir, job_id=None):
    """Find array-job run directories containing a .vc file.

    Returns a list of dicts sorted by plasma frequency, then task id.
    """
    runs = []
    for entry in sorted(os.listdir(results_dir)):
        path = os.path.join(results_dir, entry)
        vc_path = os.path.join(path, VC_FILENAME)
        match = RUN_DIR_RE.match(entry)
        if not os.path.isdir(path) or match is None or not os.path.isfile(vc_path):
            continue
        if job_id is not None and int(match.group("job")) != job_id:
            continue

        fp_hz = float(match.group("fp"))
        if fp_hz > 0:
            label = f"fp = {fp_hz / 1e6:.4g} MHz"
        else:
            label = "vacuum (no plasma)"

        runs.append({
            "dir": path,
            "vc": vc_path,
            "job": int(match.group("job")),
            "task": int(match.group("task")),
            "fp_hz": fp_hz,
            "label": label,
        })

    runs.sort(key=lambda r: (r["fp_hz"], r["task"]))
    return runs


def plot_time_domain(run, time, voltage, current, out_path):
    fig, axes = plt.subplots(2, 1, figsize=(10, 8), sharex=True)

    axes[0].plot(time * 1e9, voltage)
    axes[0].set_ylabel("Voltage (V)")
    axes[0].set_title(f"Time Domain Signals — {run['label']}")
    axes[0].grid(True)

    axes[1].plot(time * 1e9, current)
    axes[1].set_ylabel("Current (A)")
    axes[1].set_xlabel("Time (ns)")
    axes[1].grid(True)

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_impedance(run, freqs, z_f, out_path):
    fig, axes = plt.subplots(2, 1, figsize=(10, 8), sharex=True)

    axes[0].plot(freqs / 1e6, np.abs(z_f))
    axes[0].set_ylabel("|Z| (Ohms)")
    axes[0].set_yscale("log")
    axes[0].set_title(f"Impedance — {run['label']}")
    axes[0].grid(True, which="both")

    axes[1].plot(freqs / 1e6, np.angle(z_f, deg=True), color="orange")
    axes[1].set_ylabel("Phase (Degrees)")
    axes[1].set_xlabel("Frequency (MHz)")
    axes[1].grid(True)

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_all_impedance(runs, spectra, freqs, out_path):
    fig, ax = plt.subplots(figsize=(10, 7))

    for run, z_f in zip(runs, spectra):
        if run["fp_hz"] == 0:
            ax.plot(freqs / 1e6, np.abs(z_f), color="black", linestyle="--",
                    linewidth=1.5, label=run["label"])
        else:
            ax.plot(freqs / 1e6, np.abs(z_f), label=run["label"])

    ax.set_xlabel("Frequency (MHz)")
    ax.set_ylabel("|Z| (Ohms)")
    ax.set_yscale("log")
    ax.set_title("Impedance Spectra — Plasma Frequency Sweep")
    ax.grid(True, which="both")
    ax.legend(fontsize=8)

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(
        description="Generate per-run and combined impedance plots from a "
                    "PFFDTD plasma-frequency sweep array job.")
    parser.add_argument("--results", default="results",
                        help="Directory containing the array-job output "
                             "directories (default: results)")
    parser.add_argument("--out", default="plots_sweep",
                        help="Directory to save plots into (default: plots_sweep)")
    parser.add_argument("--job", type=int, default=None,
                        help="Only include runs from this SLURM_ARRAY_JOB_ID "
                             "(default: all)")
    parser.add_argument("--source", type=int, default=1,
                        help="Source number to extract (default: 1)")
    parser.add_argument("--fmin", type=float, default=0.5,
                        help="DTFT start frequency in MHz (default: 0.5)")
    parser.add_argument("--fmax", type=float, default=15.0,
                        help="DTFT stop frequency in MHz (default: 15)")
    parser.add_argument("--fstep", type=float, default=0.01,
                        help="DTFT frequency step in MHz (default: 0.01)")
    args = parser.parse_args()

    if not os.path.isdir(args.results):
        print(f"Error: results directory '{args.results}' not found.")
        return 1

    runs = find_run_dirs(args.results, args.job)
    if not runs:
        print(f"Error: no run directories with a {VC_FILENAME} file found "
              f"in '{args.results}'.")
        return 1

    print(f"Found {len(runs)} runs in '{args.results}':")
    for run in runs:
        print(f"  [task {run['task']:>2}] {run['dir']}  ({run['label']})")

    os.makedirs(args.out, exist_ok=True)

    freq_range_hz = (args.fmin * 1e6, args.fmax * 1e6, args.fstep * 1e6)
    processed = []
    spectra = []

    for run in runs:
        try:
            time, voltage, current = load_voltage_current(run["vc"], args.source)
        except Exception as e:
            print(f"WARNING: skipping {run['dir']}: {e}")
            continue

        print(f"Processing {run['dir']} ({len(time)} samples)...")
        freqs, v_f = compute_dtft(time, voltage, freq_range_hz=freq_range_hz)
        _, i_f = compute_dtft(time, current, freq_range_hz=freq_range_hz)
        z_f = compute_impedance(v_f, i_f)

        tag = os.path.basename(run["dir"].rstrip("/"))
        plot_time_domain(run, time, voltage, current,
                         os.path.join(args.out, f"{tag}_vi.png"))
        plot_impedance(run, freqs, z_f,
                       os.path.join(args.out, f"{tag}_impedance.png"))

        processed.append(run)
        spectra.append(z_f)

    if not processed:
        print("Error: no runs could be processed.")
        return 1

    combined_path = os.path.join(args.out, "impedance_spectra_all.png")
    plot_all_impedance(processed, spectra, freqs, combined_path)

    print(f"\nDone. {len(processed)} runs plotted "
          f"({2 * len(processed) + 1} figures) in '{args.out}'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())