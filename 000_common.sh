#!/bin/bash
# Common settings, sourced by the step scripts.

# ── Storage (DESY NAF) ──────────────────────────────────────────────────────
# Arrays, scored arrays and BDT models go to dust. Export BASEDIR to use another place.
BASEDIR="${BASEDIR:-/data/dust/user/${USER}/btv/phys_btag/sfb-ttkinfit}"
BASEDIR_ARRAYS="${BASEDIR}/arrays"          # step 02 output
BASEDIR_ARRAYS_BDT="${BASEDIR}/arrays_bdt"  # step 05 output (arrays + kindisc)
BASEDIR_BDT="${BASEDIR}/bdt"                # step 04 output (XGBoost models)

for _d in "${BASEDIR}" "${BASEDIR_ARRAYS}" "${BASEDIR_ARRAYS_BDT}" "${BASEDIR_BDT}"; do
    [[ -d "${_d}" ]] || echo "WARNING: directory does not exist (yet): ${_d}" >&2
done

# ── Kinematic discriminant: XGBoost BDT or NN ───────────────────────────────
# Selects which scored arrays steps 06-08 read. With "nn" every output of those
# steps gets the suffix "_nn", so the NN chain never overwrites the BDT chain.
#   KINDISC_MODEL=nn bash 06_make_templates.sh
KINDISC_MODEL=${KINDISC_MODEL:-xgboost}
case "${KINDISC_MODEL}" in
    xgboost) KINDISC_TAG="" ;;
    nn)      KINDISC_TAG="_nn" ;;
    *)
        echo "ERROR: KINDISC_MODEL='${KINDISC_MODEL}' (use 'xgboost' or 'nn')" >&2
        exit 1
        ;;
esac

export BASEDIR BASEDIR_ARRAYS BASEDIR_ARRAYS_BDT BASEDIR_BDT KINDISC_MODEL KINDISC_TAG
