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
    python visualization/plot_array_sweep.py --tmax 200   # use only first 200 ns
    python visualization/plot_array_sweep.py --format pgf   # LaTeX-native vector output
    python visualization/plot_array_sweep.py --format pdf   # vector, no LaTeX needed
"""

import argparse
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from pffdtd_loader import load_voltage_current
from utils import compute_dtft, compute_impedance
from balmain import balmain_impedance

VC_FILENAME = "data.vc"
RUN_DIR_RE = re.compile(r"^(?P<job>\d+)_(?P<task>\d+)_fp(?P<fp>.+)$")
RASTER_FORMATS = {"png", "pdf", "svg", "eps"}


def save_figure(fig, out_path, fmt):
    if fmt in RASTER_FORMATS:
        fig.savefig(out_path, dpi=150)
    else:
        fig.savefig(out_path)
    plt.close(fig)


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


def truncate_time_window(time, voltage, current, tmax_ns):
    """Keep only samples within the first tmax_ns nanoseconds.

    If tmax_ns is None, the signals are returned unchanged.
    """
    if tmax_ns is None:
        return time, voltage, current

    t_max_s = tmax_ns * 1e-9
    mask = time <= t_max_s
    if not np.any(mask):
        raise ValueError(
            f"No samples within the first {tmax_ns:g} ns "
            f"(time range: {time[0] * 1e9:.3g} to {time[-1] * 1e9:.3g} ns).")
    return time[mask], voltage[mask], current[mask]


def plot_time_domain(run, time, voltage, current, out_path, fmt):
    fig, axes = plt.subplots(2, 1, figsize=(10, 8), sharex=True)

    axes[0].plot(time * 1e9, voltage)
    axes[0].set_ylabel("Voltage (V)")
    axes[0].set_title(f"Time Domain Signals \u2014 {run['label']}")
    axes[0].grid(True)

    axes[1].plot(time * 1e9, current)
    axes[1].set_ylabel("Current (A)")
    axes[1].set_xlabel("Time (ns)")
    axes[1].grid(True)

    fig.tight_layout()
    save_figure(fig, out_path, fmt)


def plot_impedance(run, freqs, z_f, out_path, fmt, z_balmain=None):
    fig, axes = plt.subplots(2, 1, figsize=(10, 8), sharex=True)

    axes[0].plot(freqs / 1e6, np.abs(z_f), label="PFFDTD")
    if z_balmain is not None:
        axes[0].plot(freqs / 1e6, np.abs(z_balmain), color="red",
                     linestyle="--", label="Balmain model")
    axes[0].set_ylabel("|Z| (Ohms)")
    axes[0].set_yscale("log")
    axes[0].set_title(f"Impedance \u2014 {run['label']}")
    axes[0].grid(True, which="both")
    axes[0].legend(fontsize=8)

    axes[1].plot(freqs / 1e6, np.angle(z_f, deg=True), color="orange",
                 label="PFFDTD")
    if z_balmain is not None:
        axes[1].plot(freqs / 1e6, np.angle(z_balmain, deg=True), color="red",
                     linestyle="--", label="Balmain model")
    axes[1].set_ylabel("Phase (Degrees)")
    axes[1].set_xlabel("Frequency (MHz)")
    axes[1].grid(True)
    axes[1].legend(fontsize=8)

    fig.tight_layout()
    save_figure(fig, out_path, fmt)


def plot_all_impedance(runs, spectra, freqs, out_path, fmt):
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
    ax.set_title("Impedance Spectra \u2014 Plasma Frequency Sweep")
    ax.grid(True, which="both")
    ax.legend(fontsize=8)

    fig.tight_layout()
    save_figure(fig, out_path, fmt)


def main():
    parser = argparse.ArgumentParser(
        description="Generate per-run and combined impedance plots from a "
                    "PFFDTD plasma-frequency sweep array job.")
    parser.add_argument("--results", default="results",
                        help="Directory containing the array-job output "
                             "directories (default: results)")
    parser.add_argument("--out", default="plots_sweep",
                        help="Directory to save plots into (default: plots_sweep)")
    parser.add_argument("--format", default="png",
                        choices=["png", "pdf", "svg", "pgf"],
                        help="Output figure format (default: png). 'pgf' "
                             "writes LaTeX-native vector figures but needs a "
                             "TeX binary at plot time; use 'pdf' or 'svg' "
                             "for vector output on machines without LaTeX")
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
    parser.add_argument("--tmax", type=float, default=None,
                        help="Use only the first TMAX nanoseconds of the "
                             "time-domain signals (default: use all samples)")
    parser.add_argument("--subtract-vacuum", action="store_true",
                        help="Subtract the vacuum (fp = 0) run's impedance "
                             "spectrum from every plasma run before plotting")
    parser.add_argument("--balmain", action="store_true",
                        help="Overlay the Balmain model on each per-run "
                             "impedance plot (not the combined plot)")
    parser.add_argument("--dipole-length", type=float, default=1.0,
                        help="Dipole length in metres for the Balmain model "
                             "(default: 1.0)")
    parser.add_argument("--dipole-radius", type=float, default=1e-3,
                        help="Dipole wire radius in metres for the Balmain "
                             "model (default: 0.001)")
    parser.add_argument("--cyclotron-freq", type=float, default=5.18,
                        help="Electron cyclotron frequency in Hz for the "
                             "Balmain model (default: 5.18)")
    parser.add_argument("--collision-fraction", type=float, default=0.4,
                        help="Collision frequency as a fraction of the plasma "
                             "frequency for the Balmain model, matching the "
                             "simulation's F_COLLISION (default: 0.2)")
    args = parser.parse_args()

    if not os.path.isdir(args.results):
        print(f"Error: results directory '{args.results}' not found.")
        return 1

    if args.format == "pgf":
        matplotlib.rcParams["text.usetex"] = False

    runs = find_run_dirs(args.results, args.job)
    if not runs:
        print(f"Error: no run directories with a {VC_FILENAME} file found "
              f"in '{args.results}'.")
        return 1

    window_note = (f" (first {args.tmax:g} ns)"
                   if args.tmax is not None else "")
    print(f"Found {len(runs)} runs in '{args.results}':")
    for run in runs:
        print(f"  [task {run['task']:>2}] {run['dir']}  ({run['label']})")

    os.makedirs(args.out, exist_ok=True)

    freq_range_hz = (args.fmin * 1e6, args.fmax * 1e6, args.fstep * 1e6)
    processed = []
    spectra = []

    z_vacuum = None
    if args.subtract_vacuum:
        vacuum_runs = [r for r in runs if r["fp_hz"] == 0]
        if not vacuum_runs:
            print("Error: --subtract-vacuum requires a vacuum run "
                  "(a directory with fp0) in the results directory.")
            return 1
        vr = vacuum_runs[0]
        try:
            v_time, v_volt, v_curr = load_voltage_current(vr["vc"], args.source)
            v_time, v_volt, v_curr = truncate_time_window(
                v_time, v_volt, v_curr, args.tmax)
        except Exception as e:
            print(f"Error: could not load vacuum run {vr['dir']}: {e}")
            return 1
        _, v_vf = compute_dtft(v_time, v_volt, freq_range_hz=freq_range_hz)
        _, v_if = compute_dtft(v_time, v_curr, freq_range_hz=freq_range_hz)
        z_vacuum = compute_impedance(v_vf, v_if)
        print(f"Using {vr['dir']} as the vacuum (free-space) reference.")

    for run in runs:
        try:
            time, voltage, current = load_voltage_current(run["vc"], args.source)
            time, voltage, current = truncate_time_window(
                time, voltage, current, args.tmax)
        except Exception as e:
            print(f"WARNING: skipping {run['dir']}: {e}")
            continue

        print(f"Processing {run['dir']} ({len(time)} samples)...")
        freqs, v_f = compute_dtft(time, voltage, freq_range_hz=freq_range_hz)
        _, i_f = compute_dtft(time, current, freq_range_hz=freq_range_hz)
        z_f = compute_impedance(v_f, i_f)
        if z_vacuum is not None and run["fp_hz"] > 0:
            z_f = z_f - z_vacuum

        z_balmain = None
        if args.balmain:
            if run["fp_hz"] > 0:
                omega_p = 2 * np.pi * run["fp_hz"]
                nu = 2 * np.pi * args.collision_fraction * run["fp_hz"]
                omega_c = 2 * np.pi * args.cyclotron_freq
                z_balmain = balmain_impedance(
                    2 * np.pi * freqs, args.dipole_length, args.dipole_radius,
                    omega_p, omega_c, nu)
            else:
                print(f"NOTE: skipping Balmain model for vacuum run "
                      f"{run['dir']} (fp = 0).")

        tag = os.path.basename(run["dir"].rstrip("/"))
        plot_time_domain(run, time, voltage, current,
                         os.path.join(args.out, f"{tag}_vi.{args.format}"),
                         args.format)
        plot_impedance(run, freqs, z_f,
                       os.path.join(args.out, f"{tag}_impedance.{args.format}"),
                       args.format, z_balmain=z_balmain)

        processed.append(run)
        spectra.append(z_f)

    if not processed:
        print("Error: no runs could be processed.")
        return 1

    combined_path = os.path.join(args.out,
                                 f"impedance_spectra_all.{args.format}")
    plot_all_impedance(processed, spectra, freqs, combined_path, args.format)

    print(f"\nDone. {len(processed)} runs plotted{window_note} "
          f"({2 * len(processed) + 1} figures) in '{args.out}'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
    