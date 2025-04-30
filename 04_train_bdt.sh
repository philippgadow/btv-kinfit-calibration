#!/bin/bash

# need to change this to path of samples!
INPUT_DIR=/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays_bdt/arrays_sf_ttdilep_kin_MC_Summer22_2022_BTA_ttbar/nominal/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8/


python scripts/train_kin_bdt.py $INPUT_DIR --campaign_year Summer22_2022 --max_files 10 -o BTVNanoCommissioning/KIN_MVA_BDT
python scripts/evaluate_kin_bdt.py $INPUT_DIR --campaign_year Summer22_2022 --model_base BTVNanoCommissioning/KIN_MVA_BDT  --max_files 10
