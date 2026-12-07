import argparse
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

matplotlib.rcParams.update({
    "font.family": "sans-serif",
    "font.size": 10.0,
    "axes.titlesize": 12.0,
    "axes.labelsize": 10.0,
    "xtick.labelsize": 10.0,
    "ytick.labelsize": 10.0,
    "legend.fontsize": 10.0,
    "lines.linewidth": 1.5,
    "axes.linewidth": 0.8,
    "legend.framealpha": 0.8,
})

from pffdtd_loader import load_voltage_current
from utils import compute_dtft, compute_impedance
from balmain import balmain_impedance

VC_FILENAME = "data.vc"
RUN_DIR_RE = re.compile(r"^(?P<job>\d+)_(?P<task>\d+)_fp(?P<fp>.+)$")
RASTER_FORMATS = {"png", "pdf", "svg", "eps"}


def save_figure(fig, out_path, fmt):
    if fmt in RASTER_FORMATS:
        fig.savefig(out_path, dpi=150, bbox_inches="tight", pad_inches=0.02)
    else:
        fig.savefig(out_path, bbox_inches="tight", pad_inches=0.02)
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
            label = f"$f_p$ = {fp_hz / 1e6:.4g} MHz"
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


def resonance_freqs(fp_hz, cyclotron_freq):
    """Return (cyclotron freq, upper-hybrid freq) in Hz."""
    f_uh = float(np.sqrt(fp_hz ** 2 + cyclotron_freq ** 2))
    return cyclotron_freq, f_uh


def draw_resonance_lines(ax, freqs, fp_hz, cyclotron_freq):
    """Draw vertical lines at f_c and f_uh if they fall inside the
    plotted frequency range."""
    f_ce, f_uh = resonance_freqs(fp_hz, cyclotron_freq)
    if freqs[0] <= f_ce <= freqs[-1]:
        if fp_hz == 0:
            c_label = f"$f_c$ = $f_{{uh}}$ = {f_ce / 1e6:.4g} MHz"
        else:
            c_label = f"$f_c$ = {f_ce / 1e6:.4g} MHz"
        ax.axvline(f_ce / 1e6, color="black", linestyle=":",
                   label=c_label)
    if f_uh != f_ce and freqs[0] <= f_uh <= freqs[-1]:
        ax.axvline(f_uh / 1e6, color="darkorange", linestyle="--",
                   label=f"$f_{{uh}}$ = {f_uh / 1e6:.4g} MHz")


def plot_time_domain(run, time, voltage, current, out_path, fmt,
                     xlim_ns=None):
    fig, axes = plt.subplots(2, 1, figsize=(7.0, 6.0), sharex=True)

    axes[0].plot(time * 1e9, voltage)
    axes[0].set_ylabel("$V$ (V)")
    axes[0].set_title(f"Time-Domain Voltage and Current \u2014 {run['label']}")
    axes[0].grid(True, alpha=0.3)

    axes[1].plot(time * 1e9, current)
    axes[1].set_ylabel("$I$ (A)")
    axes[1].set_xlabel("$t$ (ns)")
    axes[1].grid(True, alpha=0.3)

    if xlim_ns is not None:
        for ax in axes:
            ax.set_xlim(xlim_ns)

    save_figure(fig, out_path, fmt)


def plot_impedance(run, freqs, z_f, out_path, fmt, z_balmain=None,
                   cyclotron_freq=0.0):
    marker = "o" if len(freqs) <= 20 else None
    fig, axes = plt.subplots(2, 1, figsize=(7.0, 6.0), sharex=True)

    axes[0].plot(freqs / 1e6, np.abs(z_f), marker=marker, label="PFFDTD")
    if z_balmain is not None:
        axes[0].plot(freqs / 1e6, np.abs(z_balmain), color="red",
                     linestyle="--", marker="s" if marker else None,
                     label="Balmain")
    axes[0].set_ylabel("$|Z|$ ($\\Omega$)")
    axes[0].set_yscale("log")
    axes[0].set_title(f"Impedance Spectrum \u2014 {run['label']}")

    axes[1].plot(freqs / 1e6, np.angle(z_f, deg=True), marker=marker,
                 label="PFFDTD")
    if z_balmain is not None:
        axes[1].plot(freqs / 1e6, np.angle(z_balmain, deg=True), color="red",
                     linestyle="--", marker="s" if marker else None,
                     label="Balmain")
    axes[1].set_ylabel("Phase (degrees)")
    axes[1].set_xlabel("$f$ (MHz)")

    for ax in axes:
        draw_resonance_lines(ax, freqs, run["fp_hz"], cyclotron_freq)
        ax.grid(True, which="both", alpha=0.3)
        ax.legend()

    save_figure(fig, out_path, fmt)


def plot_all_impedance(runs, spectra, freqs, out_path, fmt):
    marker = "o" if len(freqs) <= 20 else None
    fig, ax = plt.subplots(figsize=(7.0, 4.5))

    for run, z_f in zip(runs, spectra):
        if run["fp_hz"] == 0:
            ax.plot(freqs / 1e6, np.abs(z_f), color="black", linestyle="--",
                    linewidth=1.5, marker=marker, label=run["label"])
        else:
            ax.plot(freqs / 1e6, np.abs(z_f), marker=marker, label=run["label"])

    ax.set_xlabel("$f$ (MHz)")
    ax.set_ylabel("$|Z|$ ($\\Omega$)")
    ax.set_yscale("log")
    ax.set_title("Impedance Spectra \u2014 Plasma-Frequency Sweep")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend()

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
    parser.add_argument("--vi-tmin", type=float, default=None,
                        help="Start of the time window (ns) shown in the "
                             "I-V plots (default: full range)")
    parser.add_argument("--vi-tmax", type=float, default=None,
                        help="End of the time window (ns) shown in the "
                             "I-V plots (default: full range)")
    parser.add_argument("--subtract-vacuum", action="store_true",
                        help="Subtract the vacuum (fp = 0) run's impedance "
                             "spectrum from every plasma run before plotting")
    parser.add_argument("--balmain", action="store_true",
                        help="Overlay the Balmain model on each per-run "
                             "impedance plot (not the combined plot) and write "
                             "an error summary CSV")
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
        _, f_uh = resonance_freqs(run["fp_hz"], args.cyclotron_freq)
        print(f"  [task {run['task']:>2}] {run['dir']}  ({run['label']}; "
              f"f_uh = {f_uh / 1e6:.4g} MHz)")

    os.makedirs(args.out, exist_ok=True)

    freq_range_hz = (args.fmin * 1e6, args.fmax * 1e6, args.fstep * 1e6)
    processed = []
    spectra = []
    error_rows = []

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
                print(f"NOTE: skipping Balmain for vacuum run "
                      f"{run['dir']} (fp = 0).")

        if z_balmain is not None:
            mag_err = ((np.abs(z_balmain) - np.abs(z_f))
                       / np.maximum(np.abs(z_f), 1e-12))
            rms_mag_err = float(np.sqrt(np.mean(mag_err ** 2)) * 100.0)
            phase_err = np.angle(z_f / z_balmain, deg=True)
            mean_phase_err = float(np.mean(np.abs(phase_err)))
            error_rows.append((run["task"], run["fp_hz"] / 1e6,
                               rms_mag_err, mean_phase_err))
            print(f"  Balmain vs PFFDTD: RMS |Z| error = {rms_mag_err:.2f} %, "
                  f"mean |phase| error = {mean_phase_err:.2f} deg")

        tag = os.path.basename(run["dir"].rstrip("/"))
        xlim_ns = None
        if args.vi_tmin is not None or args.vi_tmax is not None:
            xlim_ns = (
                args.vi_tmin if args.vi_tmin is not None else time[0] * 1e9,
                args.vi_tmax if args.vi_tmax is not None else time[-1] * 1e9,
            )
        plot_time_domain(run, time, voltage, current,
                         os.path.join(args.out, f"{tag}_vi.{args.format}"),
                         args.format, xlim_ns=xlim_ns)
        plot_impedance(run, freqs, z_f,
                       os.path.join(args.out, f"{tag}_impedance.{args.format}"),
                       args.format, z_balmain=z_balmain,
                       cyclotron_freq=args.cyclotron_freq)

        processed.append(run)
        spectra.append(z_f)

    if not processed:
        print("Error: no runs could be processed.")
        return 1

    if error_rows:
        err_path = os.path.join(args.out, "balmain_error.csv")
        with open(err_path, "w") as f:
            f.write("task,fp_MHz,rms_mag_err_pct,mean_phase_err_deg\n")
            for task, fp_mhz, rms_err, phase_err in error_rows:
                f.write(f"{task},{fp_mhz:.6g},{rms_err:.4f},{phase_err:.4f}\n")
        print(f"Balmain error summary written to '{err_path}'.")

    combined_path = os.path.join(args.out,
                                 f"impedance_spectra_all.{args.format}")
    plot_all_impedance(processed, spectra, freqs, combined_path, args.format)

    print(f"\nDone. {len(processed)} runs plotted{window_note} "
          f"({2 * len(processed) + 1} figures) in '{args.out}'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())