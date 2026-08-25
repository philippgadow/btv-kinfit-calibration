#!/usr/bin/env bash
#
# XGBoost-based BDT training for kinematic jet-flavour tagging.

# ── Config ──────────────────────────────────────────────────────────────────
# CAMPAIGN=Summer22; YEAR=2022
# CAMPAIGN=Summer22EE; YEAR=2022
# CAMPAIGN=Summer23; YEAR=2023
# CAMPAIGN=Summer23BPix; YEAR=2023
CAMPAIGN=Summer24; YEAR=2024
# CAMPAIGN=Prompt25; YEAR=2025
# --- Run 2 UL ---
# CAMPAIGN=2016preVFP-UL; YEAR=2016
# CAMPAIGN=2016postVFP-UL; YEAR=2016
# CAMPAIGN=2017-UL; YEAR=2017
# CAMPAIGN=2018-UL; YEAR=2018

# Low-pT variant: train on the step-03 arrays produced with LOWPT=true
# (jets from 15 GeV instead of 30 GeV). LOWPT is the single switch for the whole
# chain and is taken from the environment — do NOT hard-code it here, or this
# step would silently disagree with the rest of the pipeline:
#   LOWPT=true bash 05_train_bdt_xgboost.sh
#
# This will define BASEDIR_ARRAYS, BASEDIR_BDT, LOWPT and LOWPT_TAG.
source 000_common.sh

# MC sample name differs between Run 2 (13 TeV) and Run 3 (13.6 TeV)
if [[ "$CAMPAIGN" == *"-UL" ]]; then
  TT_SAMPLE="TTTo2L2Nu_TuneCP5_13TeV-powheg-pythia8"
else
  TT_SAMPLE="TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8"
fi

# BASEDIR_ARRAYS already points at the low-pT tree when LOWPT=true.
INPUTDIR="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin/nominal/${TT_SAMPLE}/"
OUTDIR_BDT="${BASEDIR_BDT}/${CAMPAIGN}_xgboost${LOWPT_TAG}"
PLOT_DIR="${OUTDIR_BDT}/plots"

# Fail early with an actionable message: the lowpt arrays only exist if step 03
# was run with SELECTION_MODIFIER="lowpt" for this campaign.
if [[ ! -d "${INPUTDIR}" ]]; then
  echo "ERROR: input array directory does not exist:" >&2
  echo "  ${INPUTDIR}" >&2
  if [[ "${LOWPT}" == "true" ]]; then
    echo "LOWPT=true was requested. Run step 03 with SELECTION_MODIFIER=\"lowpt\"" >&2
    echo "for ${CAMPAIGN}/${YEAR} first, or set LOWPT=false for the nominal arrays." >&2
  fi
  # These scripts are documented as "source"d, so do not exit the user's shell.
  return 1 2>/dev/null || exit 1
fi

echo "=== XGBoost BDT training ==="
echo "  Campaign: ${CAMPAIGN} (${YEAR})"
echo "  Low-pT:   ${LOWPT}"
echo "  Input:    ${INPUTDIR}"
echo "  Output:   ${OUTDIR_BDT}"

mkdir -p "${OUTDIR_BDT}" "${PLOT_DIR}"

# ── Train ───────────────────────────────────────────────────────────────────
# Modes (pass flags via "$@" or edit below):
#   Default:         5-fold CV (K-fold), ~5-15 min — best default performance
#   --tune:          Optuna hyperparameter search, ~1-2 h — best possible AUC
#   --skip-existing: resume an interrupted run — skips any category/split whose
#                    merged model already exists (per combination, not per fold)
#   --jet-ranks / --splits: train only a subset, e.g. --jet-ranks 0 --splits 1
#
# Example — resume after an interruption, keeping what already finished:
#   bash 05_train_bdt_xgboost.sh --skip-existing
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
