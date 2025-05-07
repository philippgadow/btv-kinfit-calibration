#!/bin/bash

INPUT_FILES="hists_sf_ttdilep_kin_data_Summer22_2022_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_Summer22_2022_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_Summer22_2022_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_Summer22_2022_sf_ttdilep_ki.coffea"
LUMI=7980

# INPUT_FILES="hists_sf_ttdilep_kin_test_sfbttkinfit_run3/hists_sf_ttdilep_kin_test_sfbttkinfit_run3.coffea"
# LUMI=160 # .4pb - you might have to try some values because in the test file only a fraction of data and MC is used

VARIABLES=all
# VARIABLES=close_mlj,far_mlj

mkdir -p output/plots/

cd BTVNanoCommissioning
python scripts/plotdataMC.py -i $INPUT_FILES  --lumi $LUMI -p sf_ttdilep_kin -v $VARIABLES --split sample_flav
# python scripts/plotdataMC.py -i $INPUT_FILES  --lumi $LUMI -p sf_ttdilep_kin -v $VARIABLES --split flavor --log

cp -r plot ../output/plots/input_features
cd -
