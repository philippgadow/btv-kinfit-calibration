#!/bin/bash
MC_CAMPAIGN=Summer24
MC_YEAR=2024

# 2022 preEE
# DATA_CAMPAIGN=Summer22
# DATA_YEAR=2022
# only need C and D data campaigns in 2022 preEE

# 2022 postEE
# DATA_CAMPAIGN=Summer22EE
# only need E and F data campaigns in 2022 postEE
# DATA_YEAR=2022

# 2023 preBPix
# DATA_CAMPAIGN=Summer23
# DATA_YEAR=2023

# 2023 postBPix
# DATA_CAMPAIGN=Summer23BPix
# DATA_YEAR=2023

# 2024
DATA_CAMPAIGN=Summer24
DATA_YEAR=2024

# 2025
# DATA_CAMPAIGN=Prompt25
# DATA_YEAR=2025

# --- Run 2 UL NanoAODv15 reprocessing ---
# 2016 preVFP (APV)
# DATA_CAMPAIGN=2016preVFP-UL
# DATA_YEAR=2016
# MC_CAMPAIGN=2016preVFP-UL
# MC_YEAR=2016

# 2016 postVFP
# DATA_CAMPAIGN=2016postVFP-UL
# DATA_YEAR=2016
# MC_CAMPAIGN=2016postVFP-UL
# MC_YEAR=2016

# 2017
# DATA_CAMPAIGN=2017D-UL
# DATA_YEAR=2017
# MC_CAMPAIGN=2017-UL
# MC_YEAR=2017

# 2018
# DATA_CAMPAIGN=2018-UL
# DATA_YEAR=2018
# MC_CAMPAIGN=2018-UL
# MC_YEAR=2018

WORKFLOW=sf_ttdilep_kin
GRID_PROXY=$HOME/x509up_u`id -u`

# ---------------- Low-pT variant ----------------
# LOWPT is the single switch for the whole chain (steps 03-08); see 000_common.sh.
# Here it selects the workflow's selectionModifier, which lowers the jet
# threshold from 30 to 15 GeV and makes the workflow write to the "<arrays>_lowpt"
# tree. Deriving it from LOWPT (rather than hard-coding a second, independent
# switch) is what keeps the arrays and every downstream path consistent: a
# mismatch would silently pair low-pT output paths with nominal arrays.
#
#   LOWPT=true bash 03_run_sf_ttbar_kin_runner.sh
source 000_common.sh
if [[ "${LOWPT}" == "true" ]]; then
    SELECTION_MODIFIER="lowpt"  # jets from 15 GeV
else
    SELECTION_MODIFIER=""       # default, jets from 30 GeV
fi

echo ">>> LOWPT=${LOWPT}  ->  selectionModifier='${SELECTION_MODIFIER}'"

# ---------------- Same-sign control region (low-pT only) ----------------
# The data-driven fake-lepton estimate needs the same selection with the e-mu
# charge requirement inverted. It is only used for the low-pT slices, so the
# extra pass runs only when LOWPT=true. Set RUN_SAMESIGN=0 to skip it.
# Outputs land in a separate array tree (arrays_lowpt_samesign) -- the
# opposite-sign arrays are never touched.
RUN_SAMESIGN=${RUN_SAMESIGN:-1}
if [[ "${LOWPT}" == "true" && "$RUN_SAMESIGN" -eq 1 ]]; then
    SS_MODIFIER="lowpt_samesign"
    echo ">>> same-sign control region ENABLED -> selectionModifier='${SS_MODIFIER}'"
else
    SS_MODIFIER=""
fi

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
mkdir -p BTVNanoCommissioning/metadata/${DATA_CAMPAIGN}/
cp metadata/${DATA_CAMPAIGN}/* BTVNanoCommissioning/metadata/${DATA_CAMPAIGN}/
if [[ "$MC_CAMPAIGN" != "$DATA_CAMPAIGN" ]]; then
    mkdir -p BTVNanoCommissioning/metadata/${MC_CAMPAIGN}/
    cp metadata/${MC_CAMPAIGN}/* BTVNanoCommissioning/metadata/${MC_CAMPAIGN}/
fi

cd BTVNanoCommissioning

# The arrays also carry the raw inputs of the per-jet NN (kinfit_nn_training):
# jetphi/jetmass (next to jetpt/jeteta), lep_{pt,eta,phi,mass,pdgId,charge}
# (2 leptons, leading pT first) and met_pt/met_phi. One production serves both
# the BDT (06_apply_bdt_xgboost.sh) and the NN (06_apply_nn_onnx.sh).
# When producing the inputs for the BDT training and the final fit, we need to run the main MC and data samples, plus the alternative systematic MC samples (ttbar variations). The minor MC backgrounds (single top, diboson, semileptonic ttbar) are optional, but can be included in the data/MC comparison plots and in the fit if desired. Only the nominal main ttbar sample is used for the BDT training. Therefore, the default configuration is to run data, the main MC (just ttbar) and the alternative systematic MC samples. The minor MC backgrounds are optional and can be run by setting RUN_MINOR_MC=1 below.

# DATA
RUN_DATA=1
if [ $RUN_DATA -eq 1 ]; then
    python runner.py --wf $WORKFLOW \
        --json metadata/${DATA_CAMPAIGN}/data_${DATA_CAMPAIGN}_${DATA_YEAR}_sf_ttdilep_kin.json  --campaign ${DATA_CAMPAIGN} --year ${DATA_YEAR} \
        --isSyst=False --voms=${GRID_PROXY} --isArray \
        --executor=${EXECUTOR} --workers=1 --scaleout=${NJOBS} --memory=${DASK_MEMORY} --disk=${DASK_DISK} \
    --chunk=${CHUNK_DATA} --retries=${RETRIES} --fsize=${FSIZE} --index=0,0  --skip-structure-validation --selectionModifier="${SELECTION_MODIFIER}"
fi

# MAIN MC + JES/JER variations + ttbar systematics
# JEC setting: JEC_total (just the total JEC uncertainty), JEC_up, JEC_down, JER_up, JER_down
# JEC setting: JEC_reduced (JEC split in reduced JEC uncertainty scheme), several sources of JEC, JER_up, JER_down
RUN_MC=1
if [ $RUN_MC -eq 1 ]; then
    python runner.py --wf $WORKFLOW \
        --json metadata/${MC_CAMPAIGN}/MC_${MC_CAMPAIGN}_${MC_YEAR}_sf_ttdilep_kin.json  --campaign ${MC_CAMPAIGN} --year ${MC_YEAR} \
        --isSyst=False --voms=${GRID_PROXY} --skipbadfiles --executor=${EXECUTOR} \
        --workers=1 --scaleout=${NJOBS} --memory=${DASK_MEMORY} --disk=${DASK_DISK} --isArray \
        --ttbar-reweights full \
        --chunk=${CHUNK_MC} --retries=${RETRIES} --fsize=${FSIZE} --index=0,0 --skip-structure-validation --skipbadfiles --selectionModifier="${SELECTION_MODIFIER}"
fi

# MINOR MC
RUN_MINOR_MC=0
if [ $RUN_MINOR_MC -eq 1 ]; then
    python runner.py --wf $WORKFLOW \
        --json metadata/${MC_CAMPAIGN}/minor_MC_${MC_CAMPAIGN}_${MC_YEAR}_sf_ttdilep_kin.json  --campaign ${MC_CAMPAIGN} --year ${MC_YEAR} \
        --isSyst=False --voms=${GRID_PROXY} --workers=1 --isArray --executor=${EXECUTOR} --scaleout=${NJOBS} --memory=${DASK_MEMORY} --disk=${DASK_DISK} \
        --chunk=${CHUNK_MC} --retries=${RETRIES} --fsize=${FSIZE} --index=0,0 --skip-structure-validation --skipbadfiles --selectionModifier="${SELECTION_MODIFIER}"
fi

# SYST MC (alternative samples)
RUN_SYST_MC=0
if [ $RUN_SYST_MC -eq 1 ]; then 
    python runner.py --wf $WORKFLOW \
        --json metadata/${MC_CAMPAIGN}/syst_MC_${MC_CAMPAIGN}_${MC_YEAR}_sf_ttdilep_kin.json  --campaign ${MC_CAMPAIGN} --year ${MC_YEAR} \
        --isSyst=False --voms=${GRID_PROXY} --workers=1 --skipbadfiles --isArray --executor=${EXECUTOR} \
        --scaleout=${NJOBS} --memory=${DASK_MEMORY} --disk=${DASK_DISK} --chunk=${CHUNK_MC} --retries=${RETRIES} --fsize=${FSIZE} --index=0,0 --skip-structure-validation  --selectionModifier="${SELECTION_MODIFIER}"
fi
# ---------------- Same-sign pass (inputs for the fake templates) ----------
# Data carries the fakes; the prompt MC is needed to subtract genuine same-sign
# events (WZ, ZZ, charge mis-ID) before the remainder can be called "fakes".
if [[ -n "$SS_MODIFIER" ]]; then
    echo ""
    echo "=============================================================="
    echo " Same-sign control region  (fake-lepton estimate inputs)"
    echo "=============================================================="
    # Mirror the nominal RUN_* toggles: producing a same-sign tree for a sample
    # whose opposite-sign counterpart was skipped wastes hours and yields an
    # unusable half-populated control region. Override with SS_JSONS="data MC".
    SS_JSONS=${SS_JSONS:-}
    if [[ -z "$SS_JSONS" ]]; then
        [[ ${RUN_DATA:-0}     -eq 1 ]] && SS_JSONS="$SS_JSONS data"
        [[ ${RUN_MC:-0}       -eq 1 ]] && SS_JSONS="$SS_JSONS MC"
        [[ ${RUN_MINOR_MC:-0} -eq 1 ]] && SS_JSONS="$SS_JSONS minor_MC"
    fi
    if [[ -z "${SS_JSONS// }" ]]; then
        echo ">>> no RUN_* stage enabled; skipping the same-sign pass"
        echo "    (the fake estimate needs data + MC + minor_MC)"
    fi
    for SS_JSON in $SS_JSONS; do
        echo ">>> same-sign ${SS_JSON}"
        # Data and MC use different chunk sizes and can live in different
        # campaigns (e.g. 2025 data with Summer24 MC); mirror the nominal
        # passes per sample rather than assuming one shared CAMPAIGN/YEAR.
        if [[ "$SS_JSON" == "data" ]]; then
            SS_CHUNK=${CHUNK_DATA}; SS_CAMPAIGN=${DATA_CAMPAIGN}; SS_YEAR=${DATA_YEAR}
        else
            SS_CHUNK=${CHUNK_MC}; SS_CAMPAIGN=${MC_CAMPAIGN}; SS_YEAR=${MC_YEAR}
        fi
        python runner.py --wf $WORKFLOW \
            --json metadata/${SS_CAMPAIGN}/${SS_JSON}_${SS_CAMPAIGN}_${SS_YEAR}_sf_ttdilep_kin.json \
            --campaign ${SS_CAMPAIGN} --year ${SS_YEAR} \
            --isSyst=False --voms=${GRID_PROXY} --workers=1 --isArray --executor=${EXECUTOR} \
            --scaleout=${NJOBS} --memory=${DASK_MEMORY} --disk=${DASK_DISK} \
            --chunk=${SS_CHUNK} --retries=${RETRIES} --fsize=${FSIZE} --index=0,0 \
            --skip-structure-validation --skipbadfiles \
            --selectionModifier="${SS_MODIFIER}" \
            --output hists_ss_${SS_JSON}.coffea \
          || echo "  [WARN] same-sign ${SS_JSON} failed; fake templates will be incomplete"
    done
fi

cd -
