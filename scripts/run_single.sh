#!/bin/bash
#SBATCH --job-name=pffdtd_sim
#SBATCH --account=reidb-meng-jhartley
#SBATCH --output=logs/pffdtd-%j.log
#SBATCH --error=logs/pffdtd-%j.log
#SBATCH --time=12:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --mem=64GB
#SBATCH --cpus-per-task=32
#SBATCH --qos=bbdefault

set -e

module purge; module load bluebear

module load bear-apps/2025b
module load foss/2025b

RUN_NAME="${SLURM_JOB_NAME}_$(date +%Y%m%dT%H%M%S)"

F_PLASMA="1.555e7"
F_COLLISION="0.2"
F_CYCLOTRON="9.65e5"
ANG_E="90"
ANG_A="0"
T="1000"

STR_FILE="inputs/patch_8.2_coarse"
EXE="build/pffdtd_parallel_${BB_CPU}"
export OMP_NUM_THREADS=${SLURM_CPUS_PER_TASK}
# ==========================================================

# Check executable exists
if [ ! -f "$EXE" ]; then
    echo "[$(date -Iseconds)] Error: No executable found."
    echo "[$(date -Iseconds)] Building executable"

    make parallel
fi

if [ ! -f "$STR_FILE.str" ]; then
    echo "[$(date -Iseconds)] Error: Could not find .str file."
    exit 1
fi

OUT_DIR="results/${SLURM_JOB_ID}_0_fp${F_PLASMA}"
mkdir -p "$OUT_DIR"

echo "[$(date -Iseconds)] Starting Simulation: ${RUN_NAME} with output directory: ${OUT_DIR}"
echo "[$(date -Iseconds)] Using Executable: ${EXE}"

echo "[$(date -Iseconds)] Start Time"
./${EXE} "${STR_FILE}" "${OUT_DIR}/data" "$F_PLASMA" "$F_COLLISION" "$F_CYCLOTRON" "$ANG_E" "$ANG_A" "$T"
echo "[$(date -Iseconds)] End Time"

echo "[$(date -Iseconds)] Simulation Complete."
echo "[$(date -Iseconds)] Results in ${OUT_DIR}"
