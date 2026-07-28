#!/bin/bash


### ------------------------------------------------
# note: you can find out how much luminosity your processed data corresponds to with the following command:
# ```
# python BTVNanoCommissioning/scripts/dump_processed.py -t all -c BTVNanoCommissioning/hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_kin/hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_kin.coffea -n sfb -j metadata/Summer24/data_Summer24_2024_sf_ttdilep_kin.json -y 2024
# ```
# 
# In case that this crashes, you need to manually set up brilcal
# ```
# source /cvmfs/cms-bril.cern.ch/cms-lumi-pog/brilws-docker/brilws-env
# brilcalc lumi --normtag /cvmfs/cms-bril.cern.ch/cms-lumi-pog/Normtags/normtag_BRIL.json -c web -i sfb_lumi.json
# ```
### ------------------------------------------------

# TODO: you might have to modify this to point to the files you have produced

# 2022
# INPUT_FILES="hists_sf_ttdilep_kin_data_Summer22_2022_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_Summer22_2022_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_Summer22_2022_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_Summer22_2022_sf_ttdilep_ki.coffea"
# LUMI=7980

# 2022EE
# INPUT_FILES="hists_sf_ttdilep_kin_data_Summer22EE_2022_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_Summer22EE_2022_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_Summer22EE_2022_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_Summer22EE_2022_sf_ttdilep_ki.coffea"
# LUMI=26670

# 2023
# INPUT_FILES="hists_sf_ttdilep_kin_data_Summer23_2023_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_Summer23_2023_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_Summer23_2023_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_Summer23_2023_sf_ttdilep_ki.coffea"
# LUMI=17794

# 2023BPix
# INPUT_FILES="hists_sf_ttdilep_kin_data_Summer23BPix_2023_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_Summer23BPix_2023_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_Summer23BPix_2023_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_Summer23BPix_2023_sf_ttdilep_ki.coffea"
# LUMI=9451

# 2024
# INPUT_FILES="hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_kin/hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_kin.coffea,hists_sf_ttdilep_kin_MC_Summer24_2024_sf_ttdilep_kin/hists_sf_ttdilep_kin_MC_Summer24_2024_sf_ttdilep_kin.coffea"
# LUMI=109634

# 2025
INPUT_FILES="hists_sf_ttdilep_kin_data_Prompt25_2025_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_Prompt25_2025_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_Prompt25_2025_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_Prompt25_2025_sf_ttdilep_ki.coffea"
LUMI=110026

# --- Run 2 UL ---
# 2016preVFP
# INPUT_FILES="hists_sf_ttdilep_kin_data_2016preVFP-UL_2016_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_2016preVFP-UL_2016_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_2016preVFP-UL_2016_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_2016preVFP-UL_2016_sf_ttdilep_ki.coffea"
# LUMI=19520

# 2016postVFP
# INPUT_FILES="hists_sf_ttdilep_kin_data_2016postVFP-UL_2016_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_2016postVFP-UL_2016_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_2016postVFP-UL_2016_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_2016postVFP-UL_2016_sf_ttdilep_ki.coffea"
# LUMI=16810

# 2017
# INPUT_FILES="hists_sf_ttdilep_kin_data_2017-UL_2017_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_2017-UL_2017_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_2017-UL_2017_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_2017-UL_2017_sf_ttdilep_ki.coffea"
# LUMI=41480

# 2018
# INPUT_FILES="hists_sf_ttdilep_kin_data_2018-UL_2018_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_2018-UL_2018_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_2018-UL_2018_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_2018-UL_2018_sf_ttdilep_ki.coffea"
# LUMI=59830


# Testing Run 3
# INPUT_FILES="hists_sf_ttdilep_kin_test_sfbttkinfit_run3/hists_sf_ttdilep_kin_test_sfbttkinfit_run3.coffea"
# LUMI=530

# Testing Run 2 UL
# INPUT_FILES="hists_sf_ttdilep_kin_test_sfbttkinfit_run2/hists_sf_ttdilep_kin_test_sfbttkinfit_run2.coffea"
# LUMI=157


# TODO: currently all varaibles are plotted, you might want to change this
VARIABLES=all

rm -r output/plots/input_features
mkdir -p output/plots/

cd BTVNanoCommissioning
python scripts/plotdataMC.py -i $INPUT_FILES  --lumi $LUMI -p sf_ttdilep_kin -v $VARIABLES --split sample_flav
python scripts/plotdataMC.py -i $INPUT_FILES  --lumi $LUMI -p sf_ttdilep_kin -v $VARIABLES --split sample_flav --log

mv plot ../output/plots/input_features
cd -
