#!/bin/bash
#SBATCH --job-name=plot_impedances
#SBATCH --account=reidb-meng-jhartley
#SBATCH --output=logs/plot-%j.log
#SBATCH --error=logs/plot-%j.log
#SBATCH --time=00:30:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --mem=64GB
#SBATCH --cpus-per-task=1
#SBATCH --qos=bbdefault

set -e

JOB_ID="63598112"

module purge; module load bluebear
module load bear-apps/2025b
module load Python/3.13.5-GCCcore-14.3.0
module load SciPy-bundle/2025.07-gfbf-2025b
module load matplotlib/3.10.5-gfbf-2025b

# Execute your Python scripts
python visualization/plot_from_array.py --results results --out results/plots/${JOB_ID}/ --job ${JOB_ID} \
    --fmin 0.1 --fmax 290 --fstep 0.1 --tmax 100 --balmain --dipole-length 1
