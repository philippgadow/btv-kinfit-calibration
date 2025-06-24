#!/bin/bash

CONFIG=metadata/test_sfbttkinfit_run3.json
GRID_PROXY=$HOME/x509up_u`id -u`
WORKFLOW=sf_ttdilep_kin # cross-check with ttdilep_sf

cd BTVNanoCommissioning


CAMPAIGN=Summer22
YEAR=2022
DAS_STRING="*Run2022*22Sep2023-v1*,*Run3Summer22NanoAODv12-130X*realistic_v5-v2"

CAMPAIGN=Summer24
YEAR=2024
DAS_STRING="*Run2024*NANOv15*,*NanoAODv15-150X_mcRun3_2024_realistic_v2*"



python scripts/fetch.py \
    --campaign $CAMPAIGN \
    --year $YEAR \
    --from_workflow ${WORKFLOW} \
    --DAS_campaign $DAS_STRING \
    --whitelist_sites "T2_DE_DESY,T2_CH_CERN" \
    --overwrite \
    --skipvalidation
cd -
