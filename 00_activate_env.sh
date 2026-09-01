#!/bin/bash

# set up grid proxy (you may have to do this in a clean shell)
if [[ $(hostname) == *"desy"* ]]; then
    source /cvmfs/grid.desy.de/etc/profile.d/grid-ui-env.sh
fi
export X509_USER_PROXY=$HOME/x509up_u`id -u`
voms-proxy-init --voms cms --valid 192:00


# if hostname has desy in it, set up the environment
if [[ $(hostname) == *"desy"* ]]; then
    USER_ID="${USER:?USER is not set}"
    export HOME="/afs/desy.de/user/${USER_ID:0:1}/${USER_ID}"
    source $HOME/miniforge3/bin/activate
    conda activate btv_coffea
    # CONDA_ENV="${CONDA_ENV:-/data/dust/user/${USER}/btv/conda_envs/btv_coffea}"
    # conda activate $CONDA_ENV
fi


# if hostname has cern in it, set up the environment
if [[ $(hostname) == *"cern"* ]]; then
    # only download miniforge if it does not exist already as miniforge3
    if [ ! -d "miniforge3" ]; then
        echo "Miniforge not found. Downloading and installing Miniforge3."
        curl -L -O "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-$(uname)-$(uname -m).sh"
        bash Miniforge3-$(uname)-$(uname -m).sh -b -p $PWD/miniforge3
        rm Miniforge3-$(uname)-$(uname -m).sh
    fi
    source miniforge3/bin/activate

    # either create your own environment
    cd BTVNanoCommissioning
    conda env create -f test_env.yml 
    conda activate btv_coffea
    cd -

    # alternatively
    # conda activate  /eos/home-m/milee/miniforge3/envs/btv_coffea
fi

cd BTVNanoCommissioning
pip install -e .
cd -
pip install -r requirements.txt
