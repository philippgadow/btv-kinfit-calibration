#!/bin/bash
# common settings for all steps

# Default settings (USER)
# Left empty so the host blocks below can fill them via ${VAR:-default};
# an exported BASEDIR from the environment still takes precedence.
BASEDIR="${BASEDIR:-}"
BASEDIR_ARRAYS=""
BASEDIR_ARRAYS_BDT=""
BASEDIR_BDT=""

# LXPLUS
if [[ $(hostname) == *"lxplus"* ]]; then
    BASEDIR="${BASEDIR:-/eos/cms/store/group/phys_btag/${USER}/ttbar_kinfit}"
    BASEDIR_ARRAYS="${BASEDIR}"
    BASEDIR_ARRAYS_BDT="${BASEDIR}"
    BASEDIR_BDT="${BASEDIR}/bdt"
fi

# DESY NAF
if [[ $(hostname) == *"desy"* ]]; then
    BASEDIR="${BASEDIR:-/data/dust/user/${USER}/btv/phys_btag/sfb-ttkinfit}"
    BASEDIR_ARRAYS="${BASEDIR}/arrays"
    BASEDIR_ARRAYS_BDT="${BASEDIR}/arrays_bdt"
    BASEDIR_BDT="${BASEDIR}/bdt"
fi

# ── Kinematic discriminant: XGBoost BDT or per-jet NN ───────────────────────
# KINDISC_MODEL selects which model fills 'kindisc' in step 06 and which scored
# arrays steps 07/08 read:
#   xgboost (default) -> 06_apply_bdt_xgboost.sh, scored arrays "..._xgboost"
#   nn                -> 06_apply_nn_onnx.sh (ONNX model from kinfit_nn_training),
#                        scored arrays "..._nn"
# KINDISC_TAG ("" or "_nn") suffixes every output of steps 06-08 (scored arrays,
# templates, datacards, fits, SFs), so the NN chain never overwrites the BDT
# chain. Both use the same step-03 arrays. This is the only place it is
# defined; the step-08 Combine scripts re-derive KINDISC_TAG locally with the
# same logic.
#
# Usage:  KINDISC_MODEL=nn bash 06_apply_nn_onnx.sh
#         KINDISC_MODEL=nn bash 07_make_templates.sh   ... and steps 07b/08
KINDISC_MODEL=${KINDISC_MODEL:-xgboost}
case "${KINDISC_MODEL}" in
    xgboost) KINDISC_TAG="" ;;
    nn)      KINDISC_TAG="_nn" ;;
    *)
        echo "ERROR: KINDISC_MODEL='${KINDISC_MODEL}' (use 'xgboost' or 'nn')" >&2
        exit 1
        ;;
esac

# Fail spectacularly if base dir is not set ;-)
if [[ -z "${BASEDIR}" ]] || [[ -z "${BASEDIR_ARRAYS}" ]] || [[ -z "${BASEDIR_ARRAYS_BDT}" ]] || [[ -z "${BASEDIR_BDT}" ]]; then
    echo "ERROR: BASEDIR not configured for this host: $(hostname)" >&2
    echo "Please set BASEDIR, BASEDIR_ARRAYS, BASEDIR_ARRAYS_BDT and BASEDIR_BDT manually or add configuration for this system" >&2
    exit 1
fi

# Verify directories exist or give warnings if not
if [[ ! -d "${BASEDIR}" ]]; then
    echo "WARNING: BASEDIR does not exist: ${BASEDIR}" >&2
fi
if [[ ! -d "${BASEDIR_ARRAYS}" ]]; then
    echo "WARNING: BASEDIR_ARRAYS does not exist: ${BASEDIR_ARRAYS}" >&2
fi
if [[ ! -d "${BASEDIR_ARRAYS_BDT}" ]]; then
    echo "WARNING: BASEDIR_ARRAYS_BDT does not exist: ${BASEDIR_ARRAYS_BDT}" >&2
fi
if [[ ! -d "${BASEDIR_BDT}" ]]; then
    echo "WARNING: BASEDIR_BDT does not exist: ${BASEDIR_BDT}" >&2
fi

# Export for use in other scripts
export BASEDIR BASEDIR_ARRAYS BASEDIR_ARRAYS_BDT BASEDIR_BDT KINDISC_MODEL KINDISC_TAG