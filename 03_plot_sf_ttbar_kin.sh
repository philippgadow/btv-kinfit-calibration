#!/bin/bash

# INPUT_FILES="hists_sf_ttdilep_kin_data_Summer22_2022_BTA_ttbar/hists_sf_ttdilep_kin_data_Summer22_2022_BTA_ttbar.coffea,hists_sf_ttdilep_kin_MC_Summer22_2022_BTA_ttbar/hists_sf_ttdilep_kin_MC_Summer22_2022_BTA_ttbar.coffea"
# LUMI=7980

INPUT_FILES="hists_sf_ttdilep_kin_test_sfbttkinfit_run3/hists_sf_ttdilep_kin_test_sfbttkinfit_run3.coffea"
LUMI=160 # .4pb

VARIABLES=all

cd BTVNanoCommissioning
python scripts/plotdataMC.py -i $INPUT_FILES  --lumi $LUMI -p sf_ttdilep_kin -v $VARIABLES --split sample
# python scripts/plotdataMC.py -i $INPUT_FILES  --lumi $LUMI -p sf_ttdilep_kin -v $VARIABLES --split sample --log
cd -
