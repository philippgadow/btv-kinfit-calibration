#!/usr/bin/env bash
#
# Step 05, NN variant: fill 'kindisc' with the per-jet NN from
# kinfit_nn_training (ONNX) instead of the XGBoost BDT.
#
# Runs exactly the same samples, condor jobs and merging as
# 05_apply_bdt_xgboost.sh / 05a_submit_bdt_condor.sh, with KINDISC_MODEL=nn:
#   scored arrays -> ${BASEDIR_ARRAYS_BDT}/<campaign>_<year>_nn/
#   condor dir    -> ${BASEDIR}/condor_bdt/<campaign>_<year>_nn/
# Input are the normal step-02 arrays (they carry the NN inputs).
#
# Models (see scripts/nn_onnx/select_kindisc_model.sh):
#   default: model_split0.onnx + model_split1.onnx in this directory if both
#            exist (each event scored by the model trained on the other parity),
#            else model.onnx (all events scored by one model; prints a warning)
#   NN_MODEL="a.onnx [b.onnx]"  to use other files
#   NN_SCALER=scaler.json       only for models exported without the
#                               standardisation (kinfit_nn_training/export_onnx.py)
#
# Then run steps 06/07 with the same switch:
#   KINDISC_MODEL=nn bash 06_make_templates.sh
#   KINDISC_MODEL=nn bash 07_run_fit_combine.sh
#
# Usage:  bash 05_apply_nn_onnx.sh
#         USE_HTCONDOR=false NJOBS=4 bash 05_apply_nn_onnx.sh

cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
export KINDISC_MODEL=nn
[[ -n "${NN_MODEL:-}" ]] && export NN_MODEL
[[ -n "${NN_SCALER:-}" ]] && export NN_SCALER
exec bash 05_apply_bdt_xgboost.sh "$@"
