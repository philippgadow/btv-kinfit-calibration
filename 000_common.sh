#!/bin/bash
# common settings for all steps

# Default settings (USER)
BASEDIR="SET_ME"
BASEDIR_ARRAYS="SET_ME"
BASEDIR_ARRAYS_BDT="SET_ME"
BASEDIR_BDT="SET_ME"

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

# Fail spectacularly if base dir is not set ;-)
if [[ "${BASEDIR}" == "SET_ME" ]] || [[ "${BASEDIR_ARRAYS}" == "SET_ME" ]] || [[ "${BASEDIR_ARRAYS_BDT}" == "SET_ME" ]] || [[ "${BASEDIR_BDT}" == "SET_ME" ]]; then
    echo "ERROR: BASEDIR not configured for this host: $(hostname)" >&2
    echo "Please set BASEDIR, BASEDIR_ARRAYS, BASEDIR_ARRAYS_BDT and BASEDIR_BDT manually or add configuration for this system" >&2
    exit 1
fi

# Optional: Verify directories exist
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
export BASEDIR BASEDIR_ARRAYS BASEDIR_ARRAYS_BDT BASEDIR_BDT