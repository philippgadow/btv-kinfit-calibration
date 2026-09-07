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
# DAS_STRING="Run2022C*-NanoAODv15-v*,Run2022D*-NanoAODv15-v*,Run3Summer22NanoAODv15-150X_mcRun3_2022_realistic_v*"

# CAMPAIGN=Summer22EE
# YEAR=2022
# DAS_STRING="Run2022E*-NanoAODv15-v*,Run2022F*-NanoAODv15-v*,Run2022G*-NanoAODv15-v*,Run3Summer22EENanoAODv15-150X_mcRun3_2022_realistic_postEE_v*"

# CAMPAIGN=Summer23
# YEAR=2023
# DAS_STRING="Run2023C*-NanoAODv15*,Run3Summer23NanoAODv15-150X_mcRun3_2023_realistic_v*"

# CAMPAIGN=Summer23BPix
# YEAR=2023
# DAS_STRING="Run2023D*-NanoAODv15*,Run3Summer23BPixNanoAODv15-150X_mcRun3_2023_realistic_postBPix_v*"

CAMPAIGN=Summer24
YEAR=2024
DAS_STRING="Run2024C-MINIv6NANOv15-v1,Run2024D-MINIv6NANOv15-v1,Run2024E-MINIv6NANOv15-v1,Run2024F-MINIv6NANOv15-v2,Run2024G-MINIv6NANOv15-v3,Run2024H-MINIv6NANOv15-v2,Run2024I-MINIv6NANOv15-v2,Run2024I-MINIv6NANOv15_v2-v2,NanoAODv15-150X_mcRun3_2024_realistic_v2"

# CAMPAIGN=Prompt25
# YEAR=2025
# DAS_STRING="Run2025C-PromptReco-v1,Run2025C-PromptReco-v2,Run2025D-PromptReco-v1,Run2025E-PromptReco-v1,Run2025F-PromptReco-v1,Run2025F-PromptReco-v2,Run2025G-PromptReco-v1,RunIII2024Summer24NanoAODv15-150X_mcRun3_2024_realistic_v2"

# --- Run 2 UL NanoAODv15 reprocessing ---
# CAMPAIGN=2016preVFP-UL
# YEAR=2016
# DAS_STRING="RunIISummer20UL16NanoAODAPVv15-BTVNanoV15_150X*,Run2016*UL2016_MiniAODv2_NanoAODv15*"

# CAMPAIGN=2016postVFP-UL
# YEAR=2016
# DAS_STRING="RunIISummer20UL16NanoAODv15-BTVNanoV15_150X*,Run2016*UL2016_MiniAODv2_NanoAODv15*"

# CAMPAIGN=2017-UL
# YEAR=2017
# DAS_STRING="RunIISummer20UL17NanoAODv15-BTVNanoV15_150X*,Run2017*UL2017_MiniAODv2_NanoAODv15*"

# CAMPAIGN=2018-UL
# YEAR=2018
# DAS_STRING="RunIISummer20UL18NanoAODv15-BTVNanoV15_150X*,Run2018*UL2018_MiniAODv2_NanoAODv15*"
# --------------------------------------------------------------------------------

python scripts/fetch.py \
    --campaign $CAMPAIGN \
    --year $YEAR \
    --from_workflow ${WORKFLOW} \
    --DAS_campaign $DAS_STRING \
    --overwrite \
    --skipvalidation
cd -

# you can use whitelist_sites to restrict the sites where jobs are submitted, e.g.:
#     --whitelist_sites "T2_DE_DESY,T2_CH_CERN" \
