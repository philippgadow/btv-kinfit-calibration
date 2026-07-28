#!/usr/bin/env bash
#
# XGBoost-based BDT training for kinematic jet-flavour tagging.

# ── Config ──────────────────────────────────────────────────────────────────
# CAMPAIGN=Summer22; YEAR=2022
# CAMPAIGN=Summer22EE; YEAR=2022
# CAMPAIGN=Summer23; YEAR=2023
# CAMPAIGN=Summer23BPix; YEAR=2023
# CAMPAIGN=Summer24; YEAR=2024
CAMPAIGN=Prompt25; YEAR=2025
# --- Run 2 UL ---
# CAMPAIGN=2016preVFP-UL; YEAR=2016
# CAMPAIGN=2016postVFP-UL; YEAR=2016
# CAMPAIGN=2017-UL; YEAR=2017
# CAMPAIGN=2018-UL; YEAR=2018

# This will define BASEDIR_ARRAYS, BASEDIR_BDT, etc.
source 000_common.sh

# MC sample name differs between Run 2 (13 TeV) and Run 3 (13.6 TeV)
if [[ "$CAMPAIGN" == *"-UL" ]]; then
  TT_SAMPLE="TTTo2L2Nu_TuneCP5_13TeV-powheg-pythia8"
else
  TT_SAMPLE="TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8"
fi

INPUTDIR="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin/nominal/${TT_SAMPLE}/"
OUTDIR_BDT="${BASEDIR_BDT}/${CAMPAIGN}_xgboost"
PLOT_DIR="${OUTDIR_BDT}/plots"

mkdir -p "${OUTDIR_BDT}" "${PLOT_DIR}"

# ── Train ───────────────────────────────────────────────────────────────────
# Modes (pass flags via "$@" or edit below):
#   Default:     5-fold CV (K-fold), ~5-15 min — best default performance
#   --tune:      Optuna hyperparameter search, ~1-2 h — best possible AUC
python scripts/bdt_xgboost/train_kin_bdt.py \
    "${INPUTDIR}" \
    --campaign "${CAMPAIGN}" \
    -o "${OUTDIR_BDT}" \
    "$@"

# ── Evaluate ────────────────────────────────────────────────────────────────
python scripts/bdt_xgboost/evaluate_kin_bdt.py \
    "${INPUTDIR}" \
    --model_base "${OUTDIR_BDT}" \
    --campaign "${CAMPAIGN}" \
    -o "${OUTDIR_BDT}/evaluation_results_${CAMPAIGN}.json" \
    --plot_dir "${PLOT_DIR}"

echo ""
echo "=== XGBoost BDT training and evaluation complete ==="
echo "  Models:  ${OUTDIR_BDT}/${CAMPAIGN}/"
echo "  Metrics: ${OUTDIR_BDT}/evaluation_results_${CAMPAIGN}.json"
echo "  Plots:   ${PLOT_DIR}/${CAMPAIGN}/"
