#!/bin/bash
# Activate the btv_coffea conda environment and install the packages.
# Source it in every new shell:  source 00_activate_env.sh
#
# MINIFORGE: your miniforge installation (default: ~/miniforge3 if it exists,
# else /data/dust/user/$USER/miniforge3; the HTCondor jobs of step 05 use the same rule).
# No grid proxy is needed: the Summer24 sample lists use local /pnfs paths.

if [[ -z "${MINIFORGE:-}" ]]; then
    if [[ -d "${HOME}/miniforge3" ]]; then
        MINIFORGE="${HOME}/miniforge3"
    else
        MINIFORGE="/data/dust/user/${USER}/miniforge3"
    fi
fi
source "${MINIFORGE}/bin/activate"
conda activate btv_coffea

cd BTVNanoCommissioning
pip install -e .
cd -
pip install -r requirements.txt
