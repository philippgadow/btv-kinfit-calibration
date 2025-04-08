#!/bin/bash

# if hostname has desy in it, set up the environment
if [[ $(hostname) == *"desy"* ]]; then
    export HOME=/afs/desy.de/user/p/pgadow
    source $HOME/miniforge3/bin/activate
    conda activate btv_coffea
    source $HOME/utils/prepareVomsProxy.sh
fi

# if hostname has cern in it, set up the environment
if [[ $(hostname) == *"cern"* ]]; then
    curl -L -O "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-$(uname)-$(uname -m).sh"
    bash Miniforge3-$(uname)-$(uname -m).sh
    micromamba activate
    conda/micromamba activate  /eos/home-m/milee/miniforge3/envs/btv_coffea
fi

cd BTVNanoCommissioning
pip install -e .
cd -