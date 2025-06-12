#!/bin/bash

CONFIG=metadata/test_sfbttkinfit_run3.json
GRID_PROXY=$HOME/x509up_u`id -u`
WORKFLOW=sf_ttdilep_kin # cross-check with ttdilep_sf

cd BTVNanoCommissioning

python scripts/fetch.py \
    --campaign Summer22 \
    --year 2022 \
    --from_workflow ${WORKFLOW} \
    --DAS_campaign "*Run2022*22Sep2023-v1*,*Run3Summer22NanoAODv12-130X*realistic_v5-v2" \
    --whitelist_sites "T2_DE_DESY,T2_CH_CERN" \
    --overwrite \
    --skipvalidation

cd -
