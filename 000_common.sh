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

# ── Low-pT variant ──────────────────────────────────────────────────────────
# Step 03 can be run with SELECTION_MODIFIER="lowpt" (jets from 15 GeV instead
# of 30 GeV). The workflow writes those arrays to a sibling tree, "<arrays>_lowpt"
# instead of "<arrays>" (see out_dir_base in
# BTVNanoCommissioning/src/BTVNanoCommissioning/workflows/sf_ttdilep_kin.py).
#
# Setting LOWPT=true redirects the array base here, once, so every step picks up
# the low-pT inputs. LOWPT_TAG is exported so each step can also suffix its own
# outputs (BDT models, scored arrays, templates, fit results) and thereby never
# overwrite the nominal chain.
#
# THIS IS THE ONLY PLACE LOWPT IS DEFINED. Individual step scripts must not
# assign it — they source this file and read LOWPT / LOWPT_TAG. Step 03 also
# derives its selectionModifier from LOWPT, so the array contents and every
# downstream path are driven by one switch and cannot disagree.
#
# (The two step-08 Combine scripts are the documented exception: they work
# entirely inside output/ and never need BASEDIR_ARRAYS, so they do not source
# this file and re-derive LOWPT_TAG locally with the same logic.)
#
# Usage:  LOWPT=true bash 03_run_sf_ttbar_kin_runner.sh
#         LOWPT=true bash 05_train_bdt_xgboost.sh   ... etc, all steps 03-08
LOWPT=${LOWPT:-false}
if [[ "${LOWPT}" == "true" ]]; then
    BASEDIR_ARRAYS="${BASEDIR_ARRAYS}_lowpt"
    LOWPT_TAG="_lowpt"
else
    LOWPT_TAG=""
fi

# ── Kinematic discriminant: XGBoost BDT or per-jet NN ───────────────────────
# KINDISC_MODEL selects which model fills 'kindisc' in step 06 and which scored
# arrays steps 07/08 read:
#   xgboost (default) -> 06_apply_bdt_xgboost.sh, scored arrays "..._xgboost"
#   nn                -> 06_apply_nn_onnx.sh (ONNX model from kinfit_nn_training),
#                        scored arrays "..._nn"
# KINDISC_TAG ("" or "_nn") suffixes every output of steps 06-08 (scored arrays,
# same-sign scores, templates, datacards, fits, SFs), exactly like LOWPT_TAG,
# so the NN chain never overwrites the BDT chain. Both use the same step-03
# arrays. As for LOWPT, this is the only place it is defined; the step-08
# Combine scripts re-derive KINDISC_TAG locally with the same logic.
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
export BASEDIR BASEDIR_ARRAYS BASEDIR_ARRAYS_BDT BASEDIR_BDT LOWPT LOWPT_TAG KINDISC_MODEL KINDISC_TAG