#!/bin/bash

INPUT_FILES="hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_Summer24_2024_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_Summer24_2024_sf_ttdilep_ki.coffea"
LUMI=100405

# Lumi 2022: 7980

# lumi 2024 total: 109080
# lumi 2024 C: 7240
# processed: 100404.637595988 (with brilcalc using BRIL tag)

# INPUT_FILES="hists_sf_ttdilep_kin_test_sfbttkinfit_run3/hists_sf_ttdilep_kin_test_sfbttkinfit_run3.coffea"
# LUMI=160 # .4pb - you might have to try some values because in the test file only a fraction of data and MC is used

VARIABLES=all
# VARIABLES=close_mlj,far_mlj

rm -r output/plots/input_features
mkdir -p output/plots/

cd BTVNanoCommissioning
python scripts/plotdataMC.py -i $INPUT_FILES  --lumi $LUMI -p sf_ttdilep_kin -v $VARIABLES --split sample_flav
python scripts/plotdataMC.py -i $INPUT_FILES  --lumi $LUMI -p sf_ttdilep_kin -v $VARIABLES --split sample_flav --log

mv plot ../output/plots/input_features
cd -
