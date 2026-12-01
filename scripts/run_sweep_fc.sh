#!/bin/bash
#SBATCH --job-name=pffdtd_fp_sweep
#SBATCH --account=reidb-meng-jhartley
#SBATCH --array=0-9
#SBATCH --output=logs/pffdtd-%A_%a.log
#SBATCH --error=logs/pffdtd-%A_%a.log
#SBATCH --time=48:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --mem=64GB
#SBATCH --cpus-per-task=1
#SBATCH --qos=bbdefault

set -euo pipefail


module purge; module load bluebear

module load bear-apps/2025b
module load foss/2025b

# Plasma frequency sweep (Hz), indexed by SLURM_ARRAY_TASK_ID.
# Keep --array=0-N above in sync with the number of entries here.
FREQS=(
    "0"                    # vacuum reference: run WITHOUT plasma physics
    "2802279.2278753663"
    "99110202.61047451"
    "140134976.91193172"
    "171618155.35288206"
    "198160971.78643498"
    "221546271.0856642"
    "242688544.69171166"
    "262131091.66445565"
    "280227922.7875366"
)

F_COLLISION="0.2"
F_CYCLOTRON="5.18"
ANG_E="90.0"
ANG_A="0.0"
T="1000"

STR_FILE="inputs/dipole_1m_new"
EXE="build/pffdtd_serial_${BB_CPU}"
# ==========================================================

# Sanity checks
if [ -z "${SLURM_ARRAY_TASK_ID:-}" ]; then
    echo "[$(date -Iseconds)] Error: SLURM_ARRAY_TASK_ID not set. Submit with 'sbatch', do not run directly."
    exit 1
fi

if [ "${SLURM_ARRAY_TASK_ID}" -ge "${#FREQS[@]}" ]; then
    echo "[$(date -Iseconds)] Error: task id ${SLURM_ARRAY_TASK_ID} out of range (${#FREQS[@]} sweep values)."
    exit 1
fi

if [ ! -x "$EXE" ]; then
    echo "[$(date -Iseconds)] Error: executable '$EXE' not found or not executable (BB_CPU='${BB_CPU:-unset}')."
    echo "[$(date -Iseconds)] Building executable"

    make serial
fi

if [ ! -f "$STR_FILE.str" ]; then
    echo "[$(date -Iseconds)] Error: Could not find $STR_FILE.str."
    exit 1
fi

F_PLASMA="${FREQS[$SLURM_ARRAY_TASK_ID]}"

# Short tag for the directory name, e.g. 2.802e+06
FP_TAG=$(printf '%.4g' "$F_PLASMA")

# %A = array job id, %a = task id -> unique dir per (submission, frequency)
OUT_DIR="results/${SLURM_ARRAY_JOB_ID}_${SLURM_ARRAY_TASK_ID}_fp${FP_TAG}"
mkdir -p "$OUT_DIR"

echo "[$(date -Iseconds)] Array task ${SLURM_ARRAY_TASK_ID}/${#FREQS[@]}: fp=${F_PLASMA} Hz"
echo "[$(date -Iseconds)] Output directory: ${OUT_DIR}"
echo "[$(date -Iseconds)] Using executable: ${EXE}"

# fp=0 must run as a pure-EM vacuum case: with plasma enabled, N_0=0 causes a
# division by zero in Ucalc() (plasma.cpp), so pass no physics args at all.
ARGS=("$STR_FILE" "${OUT_DIR}/data")
if awk "BEGIN{exit !($F_PLASMA > 0)}"; then
    ARGS+=("$F_PLASMA" "$F_COLLISION" "$F_CYCLOTRON" "$ANG_E" "$ANG_A" "$T")
fi

echo "[$(date -Iseconds)] Start Time"
./"${EXE}" "${ARGS[@]}"
echo "[$(date -Iseconds)] End Time"

echo "[$(date -Iseconds)] Simulation Complete."
echo "[$(date -Iseconds)] Results in ${OUT_DIR}"
