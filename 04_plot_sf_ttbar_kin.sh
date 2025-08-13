#!/bin/bash


# find out lumi
# python BTVNanoCommissioning/scripts/dump_processed.py -t all -c BTVNanoCommissioning/hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_ki.coffea -n sfb -j metadata/Summer24/data_Summer24_2024_sf_ttdilep_kin.json
# then
# brilcalc lumi --normtag /cvmfs/cms-bril.cern.ch/cms-lumi-pog/Normtags/normtag_BRIL.json -c web -i sfb_lumi.json

INPUT_FILES="hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_Summer24_2024_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_Summer24_2024_sf_ttdilep_ki.coffea"
LUMI=100406 # 104064202912.999725342 brilcalc

# Lumi 2022: 7980

# lumi 2024 total: 109080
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
