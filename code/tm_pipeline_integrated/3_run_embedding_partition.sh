#!/bin/bash
#SBATCH --time=0:40:00
#SBATCH --account=def-vlarivie
#SBATCH --nodes=1
#SBATCH --cpus-per-task=2
#SBATCH --job-name=embeddings
#SBATCH --mem=20G
#SBATCH --gpus-per-node=2
#SBATCH --mail-user=carolina.pradier@umontreal.ca
#SBATCH --mail-type=ALL
#SBATCH  --output="../../job_outputs/job-%u-%x-%j.out"

# ---------------------------------------------------------------------
echo "Current working directory: `pwd`"
echo "Starting run at: `date`"
# ---------------------------------------------------------------------
echo ""
echo "Job ID:  $SLURM_JOB_ID"
echo ""
# ---------------------------------------------------------------------
module load python
module load scipy-stack
module load StdEnv/2023
module load gcc arrow
module load java/11.0.22
source ~/ENV/bin/activate

# Set default minimum sample size (adjust 20 if needed)
partition=${1:-20}  # Use ${1:-default_value} for default assignment

python 3_embedding.py ../../job_outputs/embeddings $partition 
# ---------------------------------------------------------------------
echo "Job finished with exit code $? at: `date`"
# ---------------------------------------------------------------------
