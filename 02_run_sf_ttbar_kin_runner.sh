#!/bin/bash
# Step 02: run the sf_ttdilep_kin workflow (BTVNanoCommissioning) on HTCondor
# and write the per-event arrays to ${BASEDIR_ARRAYS} (see 000_common.sh).
# Sample lists: metadata/Summer24/*.json (Summer24 MC, 2024 data).
#
# Switch the four sample groups on/off with RUN_DATA, RUN_MC, RUN_MINOR_MC and
# RUN_SYST_MC below. BDT/NN training needs only the nominal ttbar MC; the full
# fit needs data, MC with --isSyst=all, the alternative ttbar samples (SYST_MC)
# and, for INCLUDE_MINOR=true in steps 06-08, the minor backgrounds.
CAMPAIGN=Summer24
YEAR=2024

WORKFLOW=sf_ttdilep_kin
GRID_PROXY=$HOME/x509up_u`id -u`

source 000_common.sh

# The workflow writes the arrays to ${SFB_ARRAY_BASE}/btv/phys_btag/sfb-ttkinfit/arrays
# (= BASEDIR_ARRAYS by default). SFB_REQUIRE_SHARED_OUTPUT=1 makes a batch job
# without the dust mount fail instead of writing the arrays somewhere else.
export SFB_ARRAY_BASE="${SFB_ARRAY_BASE:-/data/dust/user/${USER}}"
export SFB_REQUIRE_SHARED_OUTPUT="${SFB_REQUIRE_SHARED_OUTPUT:-1}"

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

# The arrays carry the inputs of both the BDT and the per-jet NN, so one
# production serves both versions of step 05.

# DATA
RUN_DATA=1
if [ $RUN_DATA -eq 1 ]; then
    python runner.py --wf $WORKFLOW \
        --json metadata/${CAMPAIGN}/data_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin.json  --campaign ${CAMPAIGN} --year ${YEAR} \
        --isSyst=False --voms=${GRID_PROXY} --isArray \
        --executor=${EXECUTOR} --workers=1 --scaleout=${NJOBS} --memory=${DASK_MEMORY} --disk=${DASK_DISK} \
    --chunk=${CHUNK_DATA} --retries=${RETRIES} --fsize=${FSIZE} --index=0,0  --skip-structure-validation
fi

# MAIN MC (ttbar dilepton). --isSyst=False: nominal only (enough for training);
# --isSyst=all: also the JES/JER/UES/lepton variations needed by the fit.
RUN_MC=1
if [ $RUN_MC -eq 1 ]; then
    python runner.py --wf $WORKFLOW \
        --json metadata/${CAMPAIGN}/MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin.json  --campaign ${CAMPAIGN} --year ${YEAR} \
        --isSyst=False --voms=${GRID_PROXY} --skipbadfiles --executor=${EXECUTOR} \
        --workers=1 --scaleout=${NJOBS} --memory=${DASK_MEMORY} --disk=${DASK_DISK} --isArray \
        --ttbar-reweights full \
        --chunk=${CHUNK_MC} --retries=${RETRIES} --fsize=${FSIZE} --index=0,0 --skip-structure-validation --skipbadfiles
fi

# MINOR MC (single top, diboson, semileptonic ttbar)
RUN_MINOR_MC=0
if [ $RUN_MINOR_MC -eq 1 ]; then
    python runner.py --wf $WORKFLOW \
        --json metadata/${CAMPAIGN}/minor_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin.json  --campaign ${CAMPAIGN} --year ${YEAR} \
        --isSyst=False --voms=${GRID_PROXY} --workers=1 --isArray --executor=${EXECUTOR} --scaleout=${NJOBS} --memory=${DASK_MEMORY} --disk=${DASK_DISK} \
        --chunk=${CHUNK_MC} --retries=${RETRIES} --fsize=${FSIZE} --index=0,0 --skip-structure-validation --skipbadfiles
fi

# SYST MC (alternative ttbar samples: tune, top mass, hdamp)
RUN_SYST_MC=0
if [ $RUN_SYST_MC -eq 1 ]; then 
    python runner.py --wf $WORKFLOW \
        --json metadata/${CAMPAIGN}/syst_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin.json  --campaign ${CAMPAIGN} --year ${YEAR} \
        --isSyst=False --voms=${GRID_PROXY} --workers=1 --skipbadfiles --isArray --executor=${EXECUTOR} \
        --scaleout=${NJOBS} --memory=${DASK_MEMORY} --disk=${DASK_DISK} --chunk=${CHUNK_MC} --retries=${RETRIES} --fsize=${FSIZE} --index=0,0 --skip-structure-validation 
fi
cd -
