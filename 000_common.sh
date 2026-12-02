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
# Step 05 has one script per model, each writing its own scored arrays:
#   05_apply_bdt_xgboost.sh -> "<campaign>_<year>_xgboost"
#   05_apply_nn_onnx.sh     -> "<campaign>_<year>_nn"
# KINDISC_MODEL selects which of the two steps 06, 07 and 08 read. KINDISC_TAG
# ("" or "_nn") suffixes their outputs (templates, plots, datacards, fits, SFs), so the
# NN chain never overwrites the BDT chain. The step-08 Combine scripts do not
# source this file and re-derive KINDISC_TAG locally with the same logic.
#
# Usage:  bash 05_apply_nn_onnx.sh
#         KINDISC_MODEL=nn bash 06_make_templates.sh
#         KINDISC_MODEL=nn bash 07_plot_templates.sh
#         KINDISC_MODEL=nn bash 08_run_fit_combine.sh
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