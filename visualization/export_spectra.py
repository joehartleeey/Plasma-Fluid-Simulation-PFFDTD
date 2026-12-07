
import argparse
import json
import os
import sys

import numpy as np

from pffdtd_loader import load_voltage_current
from utils import compute_dtft, compute_impedance
from balmain import balmain_impedance
from plot_sweep import find_run_dirs, truncate_time_window  # rename module if needed

VC_FILENAME = "data.vc"


def main():
    parser = argparse.ArgumentParser(
        description="Export DTFT and impedance spectra for all runs to .npz files.")
    parser.add_argument("--results", default="results")
    parser.add_argument("--out", default="spectra_export")
    parser.add_argument("--job", type=int, default=None)
    parser.add_argument("--source", type=int, default=1)
    parser.add_argument("--fmin", type=float, default=0.5)
    parser.add_argument("--fmax", type=float, default=15.0)
    parser.add_argument("--fstep", type=float, default=0.01)
    parser.add_argument("--tmax", type=float, default=None)
    parser.add_argument("--no-time", action="store_true",
                        help="Skip exporting time-domain signals (smaller files)")
    parser.add_argument("--subtract-vacuum", action="store_true")
    parser.add_argument("--balmain", action="store_true")
    parser.add_argument("--dipole-length", type=float, default=1.0)
    parser.add_argument("--dipole-radius", type=float, default=1e-3)
    parser.add_argument("--cyclotron-freq", type=float, default=5.18)
    parser.add_argument("--collision-fraction", type=float, default=0.4)
    args = parser.parse_args()

    if not os.path.isdir(args.results):
        print(f"Error: results directory '{args.results}' not found.")
        return 1

    runs = find_run_dirs(args.results, args.job)
    if not runs:
        print(f"Error: no run directories with a {VC_FILENAME} file found "
              f"in '{args.results}'.")
        return 1

    os.makedirs(args.out, exist_ok=True)
    freq_range_hz = (args.fmin * 1e6, args.fmax * 1e6, args.fstep * 1e6)

    z_vacuum = None
    if args.subtract_vacuum:
        vacuum_runs = [r for r in runs if r["fp_hz"] == 0]
        if not vacuum_runs:
            print("Error: --subtract-vacuum requires a vacuum run (fp0).")
            return 1
        vr = vacuum_runs[0]
        t, v, c = load_voltage_current(vr["vc"], args.source)
        t, v, c = truncate_time_window(t, v, c, args.tmax)
        _, vf = compute_dtft(t, v, freq_range_hz=freq_range_hz)
        _, i_f = compute_dtft(t, c, freq_range_hz=freq_range_hz)
        z_vacuum = compute_impedance(vf, i_f)
        print(f"Using {vr['dir']} as the vacuum reference.")

    manifest = []
    error_rows = []
    for run in runs:
        try:
            time, voltage, current = load_voltage_current(run["vc"], args.source)
            time, voltage, current = truncate_time_window(time, voltage, current, args.tmax)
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
        if args.balmain and run["fp_hz"] > 0:
            omega_p = 2 * np.pi * run["fp_hz"]
            nu = 2 * np.pi * args.collision_fraction * run["fp_hz"]
            omega_c = 2 * np.pi * args.cyclotron_freq
            z_balmain = balmain_impedance(
                2 * np.pi * freqs, args.dipole_length, args.dipole_radius,
                omega_p, omega_c, nu)
            mag_err = ((np.abs(z_balmain) - np.abs(z_f))
                       / np.maximum(np.abs(z_f), 1e-12))
            rms_mag_err = float(np.sqrt(np.mean(mag_err ** 2)) * 100.0)
            mean_phase_err = float(np.mean(np.abs(np.angle(z_f / z_balmain, deg=True))))
            error_rows.append((run["task"], run["fp_hz"] / 1e6,
                               rms_mag_err, mean_phase_err))
            print(f"  Balmain vs PFFDTD: RMS |Z| error = {rms_mag_err:.2f} %, "
                  f"mean |phase| error = {mean_phase_err:.2f} deg")

        tag = os.path.basename(run["dir"].rstrip("/"))
        data = {
            "freqs_hz": freqs,
            "v_f": v_f,
            "i_f": i_f,
            "z_pffdtd": z_f,
            "fp_hz": run["fp_hz"],
            "task": run["task"],
            "job": run["job"],
            "label": run["label"],
        }
        if z_balmain is not None:
            data["z_balmain"] = z_balmain
        if not args.no_time:
            data["time_s"] = time
            data["voltage_v"] = voltage
            data["current_a"] = current
        npz_path = os.path.join(args.out, f"{tag}.npz")
        np.savez_compressed(npz_path, **data)
        manifest.append({"tag": tag, "npz": os.path.basename(npz_path),
                         "fp_hz": float(run["fp_hz"]), "task": run["task"],
                         "job": run["job"], "label": run["label"],
                         "dir": run["dir"]})
        print(f"  wrote {npz_path}")

    with open(os.path.join(args.out, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)

    if error_rows:
        err_path = os.path.join(args.out, "balmain_error.csv")
        with open(err_path, "w") as f:
            f.write("task,fp_MHz,rms_mag_err_pct,mean_phase_err_deg\n")
            for task, fp_mhz, rms_err, phase_err in error_rows:
                f.write(f"{task},{fp_mhz:.6g},{rms_err:.4f},{phase_err:.4f}\n")
        print(f"Balmain error summary written to '{err_path}'.")

    print(f"\nDone. Exported {len(manifest)} runs to '{args.out}'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
