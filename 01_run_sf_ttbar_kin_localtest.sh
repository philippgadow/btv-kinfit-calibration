#!/bin/bash

CONFIG=metadata/test_sfbttkinfit_run3.json
GRID_PROXY=$HOME/x509up_u`id -u`
WORKFLOW=sf_ttdilep_kin # cross-check with ttdilep_sf

cd BTVNanoCommissioning
python runner.py --workflow  $WORKFLOW --json $CONFIG --campaign Summer22 --year 2022 --voms $GRID_PROXY --overwrite --workers 4 --max 10 --isArray
cd -
