#!/bin/bash

# # set up grid proxy (you may have to do this in a clean shell)
# if [[ $(hostname) == *"desy"* ]]; then
#     source /cvmfs/grid.desy.de/etc/profile.d/grid-ui-env.sh
# fi
# export X509_USER_PROXY=$HOME/x509up_u`id -u`
# voms-proxy-init --voms cms --valid 192:00

source /data/dust/user/gremmelj/miniforge3/bin/activate
conda activate btv_coffea


cd BTVNanoCommissioning
pip install -e .
cd -
pip install -r requirements.txt
