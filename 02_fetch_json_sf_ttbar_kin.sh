#!/bin/bash

CONFIG=metadata/test_sfbttkinfit_run3.json
GRID_PROXY=$HOME/x509up_u`id -u`
WORKFLOW=sf_ttdilep_kin # cross-check with ttdilep_sf

cd BTVNanoCommissioning

# --------------------------------------------------------------------------------
# Choose the corresponding campaign by commenting / uncommenting the lines below
# --------------------------------------------------------------------------------
# CAMPAIGN=Summer22
# YEAR=2022
# DAS_STRING="Run2022*22Sep2023-v1,Run3Summer22NanoAODv12-130X*realistic_v5-v2"

# CAMPAIGN=Summer22EE
# YEAR=2022
# DAS_STRING="Run2022*22Sep2023-v1,Run3Summer22EENanoAODv12-130X*realistic_postEE_v6-v2"

# CAMPAIGN=Summer23
# YEAR=2023
# DAS_STRING="Run2023C*22Sep2023_*-v1,Run3Summer23NanoAODv12-130X*realistic_v15-v3"

# CAMPAIGN=Summer23BPix
# YEAR=2023
# DAS_STRING="Run2023D*22Sep2023_*-v1,Run3Summer23BPixNanoAODv12-130X*realistic_postBPix_v6-v2"

# CAMPAIGN=Summer24
# YEAR=2024
# DAS_STRING="Run2024*-MINIv6NANOv15*,NanoAODv15-150X_mcRun3_2024_realistic_v2"
# DAS_STRING="Run2024C-MINIv6NANOv15-v1,Run2024D-MINIv6NANOv15-v1,Run2024E-MINIv6NANOv15-v1,Run2024F-MINIv6NANOv15-v2,Run2024G-MINIv6NANOv15-v3,Run2024H-MINIv6NANOv15-v2,Run2024I-MINIv6NANOv15-v2,Run2024I-MINIv6NANOv15_v2-v2,NanoAODv15-150X_mcRun3_2024_realistic_v2"

CAMPAIGN=Winter25
YEAR=2025
DAS_STRING="Run2025*-PromptReco-v1*,NanoAODv15-150X_mcRun3_2024_realistic_v2"
# --------------------------------------------------------------------------------

python scripts/fetch.py \
    --campaign $CAMPAIGN \
    --year $YEAR \
    --from_workflow ${WORKFLOW} \
    --DAS_campaign $DAS_STRING \
    --overwrite \
    --skipvalidation
cd -
#     --whitelist_sites "T2_DE_DESY,T2_CH_CERN" \
