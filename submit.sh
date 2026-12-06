#!/bin/bash -l
# Submit the whole ReFrame run as one small batch "driver" job.
# On ULHPC the `module` command only exists on compute nodes, so ReFrame
# runs inside this job and submits the benchmark jobs from there.
#
# Usage (from an access node, inside the repository):
#   sbatch submit.sh aion              # on the Aion access node
#   sbatch submit.sh iris              # on the Iris access node
#   sbatch submit.sh aion -n OSUModuleTest
#
#SBATCH --job-name=osu-reframe
#SBATCH --export=NONE
#SBATCH --partition=batch
#SBATCH --qos=normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --time=12:00:00
#SBATCH --output=reports/driver-%j.out

cd "${SLURM_SUBMIT_DIR}"
export SLURM_EXPORT_ENV=ALL
exec ./run.sh "$@"
