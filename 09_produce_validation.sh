#!/bin/bash
# Produce data/MC validation histograms with the ttdilep_sf workflow (emu ttbar).
#
# Besides the standard control histograms (no b-tagging SFs), the output contains
# per-jet "btagSF_*" histograms: tagged jets per WP with and without the jet's own
# fixed-WP b-jet SF, and all selected jets as tag-rate denominator.
# The SF file is set by "BTV_fixedWP" in AK4_parameters.py (Summer24 and Prompt25).
# The SF-derivation workflow sf_ttdilep_kin never applies these SFs.
#
# SELECTION:
#   kinfit   (default) selection of the SF derivation (sf_ttdilep_kin): cut-based
#            leptons, jets pT > 30 GeV, mll > 90 GeV, MET > 40 GeV. The top-pT
#            reweighting is always applied; --ttbar-reweights full (step 03) is not
#            passed, since it only adds hdamp/fragmentation variations (nominal = 1)
#            and with --isSyst=False would just run unused ONNX inference
#   default  ttdilep_sf default: emu, prompt-MVA leptons, >= 2 jets with pT > 20 GeV
#
# Reuses the sf_ttdilep_kin sample JSONs (same emu ttbar data and MC).
# Outputs: BTVNanoCommissioning/[validation_kinfit/]hists_ttdilep_sf_<json name>/...coffea
# Plot them with 10_plot_validation.sh (same CAMPAIGN and SELECTION).
#
# Usage:  bash 09_produce_validation.sh
#         CAMPAIGN=Prompt25 bash 09_produce_validation.sh   (2025 data + Summer24 MC)
#         SELECTION=default bash 09_produce_validation.sh

CAMPAIGN=${CAMPAIGN:-Summer24}
case "$CAMPAIGN" in
    Summer24) DEFAULT_YEAR=2024 ;;
    Prompt25) DEFAULT_YEAR=2025 ;;
esac
YEAR=${YEAR:-$DEFAULT_YEAR}
if [[ -z "$YEAR" ]]; then
    echo "ERROR: no default year for ${CAMPAIGN}, set YEAR=<year>" >&2
    exit 1
fi
WORKFLOW=ttdilep_sf
GRID_PROXY=$HOME/x509up_u`id -u`

SELECTION=${SELECTION:-kinfit}
case "$SELECTION" in
    default) SEL_ARGS=(); OUTDIR_ARGS=() ;;
    kinfit) SEL_ARGS=(--selectionModifier kinfit)
            OUTDIR_ARGS=(--outputdir validation_kinfit) ;;
    *)      echo "ERROR: unknown SELECTION '${SELECTION}' (use kinfit or default)" >&2; exit 1 ;;
esac

# which samples to run
RUN_DATA=${RUN_DATA:-1}
RUN_MC=${RUN_MC:-1}
RUN_MINOR_MC=${RUN_MINOR_MC:-1}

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

# fail early if the grid proxy is missing or expired
if ! voms-proxy-info -file "${GRID_PROXY}" -exists >/dev/null 2>&1; then
    echo "ERROR: grid proxy ${GRID_PROXY} missing or expired, run: voms-proxy-init --voms cms --valid 192:00" >&2
    exit 1
fi

# copy stuff
mkdir -p BTVNanoCommissioning/metadata/${CAMPAIGN}/
cp metadata/${CAMPAIGN}/* BTVNanoCommissioning/metadata/${CAMPAIGN}/

cd BTVNanoCommissioning

COMMON=(
    --wf ${WORKFLOW} --campaign ${CAMPAIGN} --year ${YEAR}
    --isSyst=False --voms=${GRID_PROXY}
    --executor=${EXECUTOR} --workers=1 --scaleout=${NJOBS} --memory=${DASK_MEMORY} --disk=${DASK_DISK}
    --retries=${RETRIES} --fsize=${FSIZE} --index=0,0 --skip-structure-validation --skipbadfiles
    "${SEL_ARGS[@]}" "${OUTDIR_ARGS[@]}"
)

# DATA
if [ $RUN_DATA -eq 1 ]; then
    python runner.py "${COMMON[@]}" --chunk=${CHUNK_DATA} \
        --json metadata/${CAMPAIGN}/data_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin.json
fi

# MAIN MC (dileptonic ttbar)
if [ $RUN_MC -eq 1 ]; then
    python runner.py "${COMMON[@]}" --chunk=${CHUNK_MC} \
        --json metadata/${CAMPAIGN}/MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin.json
fi

# MINOR MC (single top, diboson, semileptonic ttbar, ...)
if [ $RUN_MINOR_MC -eq 1 ]; then
    python runner.py "${COMMON[@]}" --chunk=${CHUNK_MC} \
        --json metadata/${CAMPAIGN}/minor_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin.json
fi

cd -
