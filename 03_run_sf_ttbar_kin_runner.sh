#!/bin/bash
DATA_CAMPAIGN=Summer23
DATA_YEAR=2023
MC_CAMPAIGN=Summer24
MC_YEAR=2024

# 2022 preEE
# CAMPAIGN=Summer22
# only need C and D data campaigns in 2022 preEE
# YEAR=2022

# 2022 postEE
# CAMPAIGN=Summer22EE
# only need E and F data campaigns in 2022 postEE
# YEAR=2022

# 2023 preBPix
# CAMPAIGN=Summer23
# YEAR=2023

# 2023 postBPix
# CAMPAIGN=Summer23BPix
# YEAR=2023

# 2024
# CAMPAIGN=Summer24
# YEAR=2024

# 2025
# CAMPAIGN=Prompt25
# YEAR=2025

# --- Run 2 UL NanoAODv15 reprocessing ---
# 2016 preVFP (APV)
# CAMPAIGN=2016preVFP-UL
# YEAR=2016

# 2016 postVFP
# CAMPAIGN=2016postVFP-UL
# YEAR=2016

# 2017
# CAMPAIGN=2017-UL
# YEAR=2017

# 2018
# CAMPAIGN=2018-UL
# YEAR=2018

WORKFLOW=sf_ttdilep_kin
GRID_PROXY=$HOME/x509up_u`id -u`

# ---------------- Runtime stability profile ----------------
# Set to "fast" for higher throughput, "stable" for fewer worker crashes.
PROFILE=fast

if [[ "$PROFILE" == "stable" ]]; then
    NJOBS=40
    CHUNK_DATA=100000
    CHUNK_MC=80000
    DASK_MEMORY=24.0
    DASK_DISK=8
    RETRIES=40
    # Keep array jobs below DESY runtime reservation (1800 s)
    FSIZE=12
else
    NJOBS=100
    CHUNK_DATA=200000
    CHUNK_MC=200000
    DASK_MEMORY=16.0
    DASK_DISK=4
    RETRIES=25
    FSIZE=50
fi

EXECUTOR=dask/condor

# copy stuff
mkdir -p BTVNanoCommissioning/metadata/${DATA_CAMPAIGN}/
cp metadata/${DATA_CAMPAIGN}/* BTVNanoCommissioning/metadata/${DATA_CAMPAIGN}/
if [[ "$MC_CAMPAIGN" != "$DATA_CAMPAIGN" ]]; then
    mkdir -p BTVNanoCommissioning/metadata/${MC_CAMPAIGN}/
    cp metadata/${MC_CAMPAIGN}/* BTVNanoCommissioning/metadata/${MC_CAMPAIGN}/
fi

cd BTVNanoCommissioning

# DATA
RUN_DATA=1
if [ $RUN_DATA -eq 1 ]; then
    python runner.py --wf $WORKFLOW \
        --json metadata/${DATA_CAMPAIGN}/data_${DATA_CAMPAIGN}_${DATA_YEAR}_sf_ttdilep_kin.json  --campaign ${DATA_CAMPAIGN} --year ${DATA_YEAR} \
        --isSyst=False --voms=${GRID_PROXY} --isArray \
        --executor=${EXECUTOR} --workers=1 --scaleout=${NJOBS} --memory=${DASK_MEMORY} --disk=${DASK_DISK} \
    --chunk=${CHUNK_DATA} --retries=${RETRIES} --fsize=${FSIZE} --index=0,0 --skipbadfiles
fi

# MAIN MC + JES/JER variations + ttbar systematics
# JEC setting: JEC_total (just the total JEC uncertainty), JEC_up, JEC_down, JER_up, JER_down
# JEC setting: JEC_reduced (JEC split in reduced JEC uncertainty scheme), several sources of JEC, JER_up, JER_down
RUN_MC=1
if [ $RUN_MC -eq 1 ]; then
    python runner.py --wf $WORKFLOW \
        --json metadata/${MC_CAMPAIGN}/MC_${MC_CAMPAIGN}_${MC_YEAR}_sf_ttdilep_kin.json  --campaign ${MC_CAMPAIGN} --year ${MC_YEAR} \
        --isSyst=JEC_reduced --voms=${GRID_PROXY} --skipbadfiles --executor=${EXECUTOR} \
        --workers=1 --scaleout=${NJOBS} --memory=${DASK_MEMORY} --disk=${DASK_DISK} --isArray \
        --ttbar-reweights full \
        --chunk=${CHUNK_MC} --retries=${RETRIES} --fsize=${FSIZE} --index=0,0 --skip-structure-validation
fi

# MINOR MC
RUN_MINOR_MC=0
if [ $RUN_MINOR_MC -eq 1 ]; then
    python runner.py --wf $WORKFLOW \
        --json metadata/${MC_CAMPAIGN}/minor_MC_${MC_CAMPAIGN}_${MC_YEAR}_sf_ttdilep_kin.json  --campaign ${MC_CAMPAIGN} --year ${MC_YEAR} \
        --isSyst=False --voms=${GRID_PROXY} --workers=1 --isArray --executor=${EXECUTOR} --scaleout=${NJOBS} --memory=${DASK_MEMORY} --disk=${DASK_DISK} \
        --chunk=${CHUNK_MC} --retries=${RETRIES} --fsize=${FSIZE} --index=0,0 --skip-structure-validation --skipbadfiles
fi

# SYST MC (alternative samples)
RUN_SYST_MC=1
if [ $RUN_SYST_MC -eq 1 ]; then 
    python runner.py --wf $WORKFLOW \
        --json metadata/${MC_CAMPAIGN}/syst_MC_${MC_CAMPAIGN}_${MC_YEAR}_sf_ttdilep_kin.json  --campaign ${MC_CAMPAIGN} --year ${MC_YEAR} \
        --isSyst=False --voms=${GRID_PROXY} --workers=1 --skipbadfiles --isArray --executor=${EXECUTOR} \
        --scaleout=${NJOBS} --memory=${DASK_MEMORY} --disk=${DASK_DISK} --chunk=${CHUNK_MC} --retries=${RETRIES} --fsize=${FSIZE} --index=0,0 --skip-structure-validation 
fi

cd -
