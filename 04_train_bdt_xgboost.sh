#!/usr/bin/env bash
#
# XGBoost-based BDT training for kinematic jet-flavour tagging.

# ── Config ──────────────────────────────────────────────────────────────────
CAMPAIGN=Summer24; YEAR=2024

# This will define BASEDIR_ARRAYS and BASEDIR_BDT.
source 000_common.sh

TT_SAMPLE="TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8"
INPUTDIR="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin/nominal/${TT_SAMPLE}/"
OUTDIR_BDT="${BASEDIR_BDT}/${CAMPAIGN}_xgboost"
PLOT_DIR="${OUTDIR_BDT}/plots"

# Fail early: the arrays only exist after step 02.
if [[ ! -d "${INPUTDIR}" ]]; then
  echo "ERROR: input array directory does not exist (run step 02 first):" >&2
  echo "  ${INPUTDIR}" >&2
  # These scripts are documented as "source"d, so do not exit the user's shell.
  return 1 2>/dev/null || exit 1
fi

echo "=== XGBoost BDT training ==="
echo "  Campaign: ${CAMPAIGN} (${YEAR})"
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
#   bash 04_train_bdt_xgboost.sh --skip-existing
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
