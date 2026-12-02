#!/bin/bash
# Run the sf_ttdilep_kin workflow (BTVNanoCommissioning) on HTCondor and write
# the per-event arrays to ${BASEDIR_ARRAYS} (see 000_common.sh).
# Campaign: Summer24 data and MC (2024). The sample lists are the pre-made
# JSONs in metadata/Summer24/.
CAMPAIGN=Summer24
YEAR=2024

WORKFLOW=sf_ttdilep_kin
GRID_PROXY=$HOME/x509up_u`id -u`

source 000_common.sh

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
    NJOBS=2000
    CHUNK_DATA=200000
    CHUNK_MC=200000
    DASK_MEMORY=16.0
    DASK_DISK=4
    RETRIES=25
    FSIZE=50
fi

EXECUTOR=dask/condor

# copy stuff
mkdir -p BTVNanoCommissioning/metadata/${CAMPAIGN}/
cp metadata/${CAMPAIGN}/* BTVNanoCommissioning/metadata/${CAMPAIGN}/

cd BTVNanoCommissioning

# The arrays also carry the raw inputs of the per-jet NN (kinfit_nn_training):
# jetphi/jetmass (next to jetpt/jeteta), lep_{pt,eta,phi,mass,pdgId,charge}
# (2 leptons, leading pT first) and met_pt/met_phi. One production serves both
# the BDT (05_apply_bdt_xgboost.sh) and the NN (05_apply_nn_onnx.sh).
# When producing the inputs for the BDT training and the final fit, we need to run the main MC and data samples, plus the alternative systematic MC samples (ttbar variations). The minor MC backgrounds (single top, diboson, semileptonic ttbar) are optional, but can be included in the data/MC comparison plots and in the fit if desired. Only the nominal main ttbar sample is used for the BDT training. Therefore, the default configuration is to run data, the main MC (just ttbar) and the alternative systematic MC samples. The minor MC backgrounds are optional and can be run by setting RUN_MINOR_MC=1 below.

# DATA
RUN_DATA=1
if [ $RUN_DATA -eq 1 ]; then
    python runner.py --wf $WORKFLOW \
        --json metadata/${CAMPAIGN}/data_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin.json  --campaign ${CAMPAIGN} --year ${YEAR} \
        --isSyst=False --voms=${GRID_PROXY} --isArray \
        --executor=${EXECUTOR} --workers=1 --scaleout=${NJOBS} --memory=${DASK_MEMORY} --disk=${DASK_DISK} \
    --chunk=${CHUNK_DATA} --retries=${RETRIES} --fsize=${FSIZE} --index=0,0  --skip-structure-validation
fi

# MAIN MC + JES/JER variations + ttbar systematics
# JEC setting: JEC_total (just the total JEC uncertainty), JEC_up, JEC_down, JER_up, JER_down
# JEC setting: JEC_reduced (JEC split in reduced JEC uncertainty scheme), several sources of JEC, JER_up, JER_down
RUN_MC=1
if [ $RUN_MC -eq 1 ]; then
    python runner.py --wf $WORKFLOW \
        --json metadata/${CAMPAIGN}/MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin.json  --campaign ${CAMPAIGN} --year ${YEAR} \
        --isSyst=False --voms=${GRID_PROXY} --skipbadfiles --executor=${EXECUTOR} \
        --workers=1 --scaleout=${NJOBS} --memory=${DASK_MEMORY} --disk=${DASK_DISK} --isArray \
        --ttbar-reweights full \
        --chunk=${CHUNK_MC} --retries=${RETRIES} --fsize=${FSIZE} --index=0,0 --skip-structure-validation --skipbadfiles
fi

# MINOR MC
RUN_MINOR_MC=0
if [ $RUN_MINOR_MC -eq 1 ]; then
    python runner.py --wf $WORKFLOW \
        --json metadata/${CAMPAIGN}/minor_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin.json  --campaign ${CAMPAIGN} --year ${YEAR} \
        --isSyst=False --voms=${GRID_PROXY} --workers=1 --isArray --executor=${EXECUTOR} --scaleout=${NJOBS} --memory=${DASK_MEMORY} --disk=${DASK_DISK} \
        --chunk=${CHUNK_MC} --retries=${RETRIES} --fsize=${FSIZE} --index=0,0 --skip-structure-validation --skipbadfiles
fi

# SYST MC (alternative samples)
RUN_SYST_MC=0
if [ $RUN_SYST_MC -eq 1 ]; then 
    python runner.py --wf $WORKFLOW \
        --json metadata/${CAMPAIGN}/syst_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin.json  --campaign ${CAMPAIGN} --year ${YEAR} \
        --isSyst=False --voms=${GRID_PROXY} --workers=1 --skipbadfiles --isArray --executor=${EXECUTOR} \
        --scaleout=${NJOBS} --memory=${DASK_MEMORY} --disk=${DASK_DISK} --chunk=${CHUNK_MC} --retries=${RETRIES} --fsize=${FSIZE} --index=0,0 --skip-structure-validation 
fi
cd -
