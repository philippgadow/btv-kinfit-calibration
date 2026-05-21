#!/bin/bash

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

# 2022 preEE
# CAMPAIGN=Summer22
# YEAR=2022

# 2025
CAMPAIGN=Prompt25
YEAR=2025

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
NJOBS=100

# copy stuff
mkdir -p BTVNanoCommissioning/metadata/${CAMPAIGN}/
cp metadata/${CAMPAIGN}/* BTVNanoCommissioning/metadata/${CAMPAIGN}/

cd BTVNanoCommissioning

# DATA
RUN_DATA=0
if [ $RUN_DATA -eq 1 ]; then
    python runner.py --wf $WORKFLOW \
        --json metadata/${CAMPAIGN}/data_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin.json  --campaign ${CAMPAIGN} --year ${YEAR} \
        --isSyst=False --voms=${GRID_PROXY} --isArray \
        --executor=dask/condor --workers=1 --scaleout=${NJOBS} --memory=8.0 --disk=4 \
        --chunk=200000 --retries=25 --fsize=50 --index=0,0 --skipbadfiles --skip-structure-validation
fi

# MAIN MC + JES/JER variations + ttbar systematics
RUN_MC=0
if [ $RUN_MC -eq 1 ]; then
    python runner.py --wf $WORKFLOW \
        --json metadata/${CAMPAIGN}/MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin.json  --campaign ${CAMPAIGN} --year ${YEAR} \
        --isSyst=JEC_total --voms=${GRID_PROXY} --skipbadfiles --executor=dask/condor \
        --workers=1 --scaleout=${NJOBS} --memory=16.0 --disk=4 --isArray \
        --ttbar-reweights full \
        --chunk=200000 --retries=25 --fsize=50 --index=0,0 --skip-structure-validation
fi

# MINOR MC
RUN_MINOR_MC=0
if [ $RUN_MINOR_MC -eq 1 ]; then
    python runner.py --wf $WORKFLOW \
        --json metadata/${CAMPAIGN}/minor_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin.json  --campaign ${CAMPAIGN} --year ${YEAR} \
        --isSyst=False --voms=${GRID_PROXY} --workers=1 --isArray --executor=dask/condor --scaleout=${NJOBS} --memory=8.0 --disk=4 \
        --chunk=200000 --retries=25 --fsize=50 --index=0,0 --skip-structure-validation --skipbadfiles
fi

# SYST MC (alternative samples)
RUN_SYST_MC=1
if [ $RUN_SYST_MC -eq 1 ]; then 
    python runner.py --wf $WORKFLOW \
        --json metadata/${CAMPAIGN}/syst_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin.json  --campaign ${CAMPAIGN} --year ${YEAR} \
        --isSyst=False --voms=${GRID_PROXY} --workers=1 --skipbadfiles --isArray --executor=dask/condor \
        --scaleout=${NJOBS} --memory=8.0 --disk=4 --chunk=200000  --retries=25 --fsize=50 --index=0,0 --skip-structure-validation 
fi

cd -
