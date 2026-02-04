#!/bin/bash

CONFIG=metadata/test_sfbttkinfit_run3.json
GRID_PROXY=$HOME/x509up_u`id -u`
WORKFLOW=sf_ttdilep_kin # alternatively you can cross-check with ttdilep_sf

cp $CONFIG BTVNanoCommissioning/metadata/

cd BTVNanoCommissioning
python runner.py --workflow  $WORKFLOW --json $CONFIG --campaign Winter25 --year 2025 --voms $GRID_PROXY --overwrite --workers 4 --max 10 --isArray --isSyst=all
cd -
