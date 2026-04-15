#!/bin/bash

CONFIG=metadata/test_sfbttkinfit_run3.json
# CONFIG=metadata/test_sfbttkinfit_run2.json
GRID_PROXY=$HOME/x509up_u`id -u`
WORKFLOW=sf_ttdilep_kin # alternatively you can cross-check with ttdilep_sf

cp $CONFIG BTVNanoCommissioning/metadata/

cd BTVNanoCommissioning
# Run 3 (Summer22)
python runner.py --workflow  $WORKFLOW --json $CONFIG --campaign Summer22 --year 2022 --voms $GRID_PROXY --overwrite --workers 4 --max 10 --isArray --isSyst=all

# # Run 2 UL (2017-UL)
# python runner.py --workflow  $WORKFLOW --json $CONFIG --campaign 2017-UL --year 2017 --voms $GRID_PROXY --overwrite --workers 4 --max 10 --isArray --isSyst=all

cd -
