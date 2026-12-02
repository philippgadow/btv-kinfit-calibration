#!/bin/bash
# Activate the btv_coffea conda environment and install the packages.
# Source it:  source 00_activate_env.sh
#
# MINIFORGE: your miniforge installation (default: /data/dust/user/$USER/miniforge3)

# Grid proxy: only needed when the sample JSONs point to root:// (xrootd) URLs.
# The Summer24 JSONs use local /pnfs paths, so no CMS proxy is required.
# if [[ $(hostname) == *"desy"* ]]; then
#     source /cvmfs/grid.desy.de/etc/profile.d/grid-ui-env.sh
# fi
# export X509_USER_PROXY=$HOME/x509up_u`id -u`
# voms-proxy-init --voms cms --valid 192:00

MINIFORGE=${MINIFORGE:-/data/dust/user/${USER}/miniforge3}
source "${MINIFORGE}/bin/activate"
conda activate btv_coffea

cd BTVNanoCommissioning
pip install -e .
cd -
pip install -r requirements.txt
