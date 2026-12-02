#!/bin/bash
# Sourced by 06_apply_bdt_xgboost.sh and 06a_submit_bdt_condor.sh after
# 000_common.sh. Selects what fills 'kindisc' from KINDISC_MODEL.
#
# In : KINDISC_MODEL, KINDISC_TAG, LOWPT_TAG, BASEDIR_BDT, BASEDIR_ARRAYS_BDT,
#      CAMPAIGN_MC, YEAR_MC
#      NN_MODEL  (optional) one ONNX file, or "split0.onnx split1.onnx" for
#                cross-application. Default: <sfb-ttkinfit>/model_split0.onnx +
#                model_split1.onnx if both exist, else <sfb-ttkinfit>/model.onnx.
#      NN_SCALER (optional) standardisation JSON, only for models exported
#                without it (see kinfit_nn_training/export_onnx.py).
# Out: APPLY_SCRIPT  absolute path of the apply script
#      APPLY_ARGS    its model arguments (after INPUT OUTPUT)
#      MODEL_BASE    XGBoost model dir (xgboost only, kept for the logs)
#      BASEDIR_FIT   scored output dir, "<campaign>_<year>_{xgboost,nn}<LOWPT_TAG>"
#
# The NN models are not LOWPT-specific: with LOWPT=true the same ONNX files are
# applied unless NN_MODEL points elsewhere.

_SFB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

case "${KINDISC_MODEL}" in
  xgboost)
    MODEL_BASE="${BASEDIR_BDT}/${CAMPAIGN_MC}_xgboost${LOWPT_TAG}"
    APPLY_SCRIPT="${_SFB_DIR}/scripts/bdt_xgboost/apply_kin_bdt.py"
    APPLY_ARGS="--model_base ${MODEL_BASE} --campaign ${CAMPAIGN_MC}"
    BASEDIR_FIT="${BASEDIR_ARRAYS_BDT}/${CAMPAIGN_MC}_${YEAR_MC}_xgboost${LOWPT_TAG}"
    ;;
  nn)
    if [[ -z "${NN_MODEL:-}" ]]; then
      if [[ -f "${_SFB_DIR}/model_split0.onnx" && -f "${_SFB_DIR}/model_split1.onnx" ]]; then
        NN_MODEL="${_SFB_DIR}/model_split0.onnx ${_SFB_DIR}/model_split1.onnx"
      else
        NN_MODEL="${_SFB_DIR}/model.onnx"
      fi
    fi
    _abs_models=""
    for _m in ${NN_MODEL}; do
      if [[ ! -f "${_m}" ]]; then
        echo "ERROR: NN model not found: ${_m}" >&2
        exit 1
      fi
      # Fail here, before any job is submitted, if the model would be refused
      # by apply_kin_nn.py: it must contain the standardisation (sidecar JSON
      # from export_onnx.py) unless NN_SCALER provides it.
      if [[ -z "${NN_SCALER:-}" ]] && \
         ! grep -qs '"includes_standardization": true' "${_m%.onnx}.json"; then
        echo "ERROR: ${_m} has no ${_m%.onnx}.json sidecar declaring the feature standardisation." >&2
        echo "       Export it with kinfit_nn_training/export_onnx.py, or set NN_SCALER=<scaler.json>." >&2
        exit 1
      fi
      _abs_models="${_abs_models} $(cd "$(dirname "${_m}")" && pwd)/$(basename "${_m}")"
    done
    MODEL_BASE="${_abs_models# }"
    APPLY_SCRIPT="${_SFB_DIR}/scripts/nn_onnx/apply_kin_nn.py"
    APPLY_ARGS="--model ${MODEL_BASE}"
    if [[ -n "${NN_SCALER:-}" ]]; then
      APPLY_ARGS="${APPLY_ARGS} --scaler $(cd "$(dirname "${NN_SCALER}")" && pwd)/$(basename "${NN_SCALER}")"
    fi
    BASEDIR_FIT="${BASEDIR_ARRAYS_BDT}/${CAMPAIGN_MC}_${YEAR_MC}_nn${LOWPT_TAG}"
    ;;
esac
echo ">>> kindisc model: ${KINDISC_MODEL} (${MODEL_BASE})"
echo ">>> scored arrays: ${BASEDIR_FIT}"
