#!/bin/bash


### ------------------------------------------------
# note: you can find out how much luminosity your processed data corresponds to with the following command:
# ```
# python BTVNanoCommissioning/scripts/dump_processed.py -t all -c BTVNanoCommissioning/hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_ki.coffea -n sfb -j metadata/Summer24/data_Summer24_2024_sf_ttdilep_kin.json -y 2024
# ```
# 
# In case that this crashes, you need to manually set up brilcal
# ```
# source /cvmfs/cms-bril.cern.ch/cms-lumi-pog/brilws-docker/brilws-env
# brilcalc lumi --normtag /cvmfs/cms-bril.cern.ch/cms-lumi-pog/Normtags/normtag_BRIL.json -c web -i sfb_lumi.json
# ```
### ------------------------------------------------

# TODO: you might have to modify this to point to the files you have produced
# 2024
# INPUT_FILES="hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_Summer24_2024_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_Summer24_2024_sf_ttdilep_ki.coffea"
# LUMI=106188

# 2025
INPUT_FILES="hists_sf_ttdilep_kin_data_Winter25_2025_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_Winter25_2025_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_Summer24_2024_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_Summer24_2024_sf_ttdilep_ki.coffea"
LUMI=52989

# TODO: currently all varaibles are plotted, you might want to change this
VARIABLES=all

rm -r output/plots/input_features
mkdir -p output/plots/

cd BTVNanoCommissioning
python scripts/plotdataMC.py -i $INPUT_FILES  --lumi $LUMI -p sf_ttdilep_kin -v $VARIABLES --split sample_flav
python scripts/plotdataMC.py -i $INPUT_FILES  --lumi $LUMI -p sf_ttdilep_kin -v $VARIABLES --split sample_flav --log

mv plot ../output/plots/input_features
cd -
