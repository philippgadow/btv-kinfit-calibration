#!/usr/bin/env bash

# Ensure a clean root environment
conda deactivate

# on lxplus activate a LCG environment to get a suitable ROOT version
# source /cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/setup.sh

# Assemble files
CAMPAIGN=Summer22_2022
BASEDIR_FIT="/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays_bdt/${CAMPAIGN}"
mkdir -p "$BASEDIR_FIT"

# # Data files
# PERIODS=("MuonEGRun2022C-22Sep2023-v1" "MuonEGRun2022D-22Sep2023-v1")
# for PERIOD in "${PERIODS[@]}"; do
#     BASEDIR_DATA="/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_data_Summer22_2022_sf_ttdilep_ki/nominal/${PERIOD}"
#     INPUT_DATA="${BASEDIR_DATA}/${PERIOD}.root"
#     OUTPUT_DATA="${BASEDIR_DATA}/${PERIOD}_BDT.root"

#     if [ ! -f "$INPUT_DATA" ]; then
#         echo "Running hadd to create ${INPUT_DATA}..."
#         hadd "$INPUT_DATA" "${BASEDIR_DATA}"/*.root
#     else
#         echo "${INPUT_DATA} already exists. Skipping hadd."
#     fi
#     root -b -q "scripts/bdt_tmva/KIN_applyClassifier.C+(\"${INPUT_DATA}\",\"${OUTPUT_DATA}\")"
#     mv "$OUTPUT_DATA" "$BASEDIR_FIT/"
# done

# # ttbar MC nominal
# BASEDIR_MC="/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_MC_Summer22_2022_sf_ttdilep_ki/nominal/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8"
# INPUT_TT_NOMINAL="${BASEDIR_MC}/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8_None.root"
# OUTPUT_TT_NOMINAL="${BASEDIR_MC}/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8_None_BDT.root"

# if [ ! -f "$INPUT_TT_NOMINAL" ]; then
#     echo "Running hadd to create ${INPUT_TT_NOMINAL}..."
#     hadd "$INPUT_TT_NOMINAL" "${BASEDIR_MC}"/*.root
# else
#     echo "${INPUT_TT_NOMINAL} already exists. Skipping hadd."
# fi
# root -b -q "scripts/bdt_tmva/KIN_applyClassifier.C+(\"${INPUT_TT_NOMINAL}\",\"${OUTPUT_TT_NOMINAL}\")"
# mv "$OUTPUT_TT_NOMINAL" "$BASEDIR_FIT/"

# # ttbar JER + JES systematics
# SYSTEMATICS=("JERDown" "JERUp" "JESDown" "JESUp")
# for SYS in "${SYSTEMATICS[@]}"; do
#     BASEDIR_MC="/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_MC_Summer22_2022_sf_ttdilep_ki/${SYS}/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8"
#     INPUT_TT="${BASEDIR_MC}/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8_${SYS}.root"
#     OUTPUT_TT="${BASEDIR_MC}/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8_${SYS}_BDT.root"

#     if [ ! -f "$INPUT_TT" ]; then
#         echo "Running hadd to create ${INPUT_TT}..."
#         hadd "$INPUT_TT" "${BASEDIR_MC}"/*.root
#     else
#         echo "${INPUT_TT} already exists. Skipping hadd."
#     fi
#     root -b -q "scripts/bdt_tmva/KIN_applyClassifier.C+(\"${INPUT_TT}\",\"${OUTPUT_TT}\")"
#     mv "$OUTPUT_TT" "$BASEDIR_FIT/"
# done

# ttbar alternative samples for systematics
SYSTEMATICS=("TTto2L2Nu_TuneCP5Up_13p6TeV_powheg-pythia8" "TTto2L2Nu_TuneCP5Down_13p6TeV_powheg-pythia8" "TTto2L2Nu_MT-175p5_TuneCP5_13p6TeV_powheg-pythia8" "TTto2L2Nu_MT-171p5_TuneCP5_13p6TeV_powheg-pythia8" "TTto2L2Nu_Hdamp-418_TuneCP5_13p6TeV_powheg-pythia8" "TTto2L2Nu_Hdamp-158_TuneCP5_13p6TeV_powheg-pythia8")
for SYS in "${SYSTEMATICS[@]}"; do
    BASEDIR_MC="/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_syst_MC_Summer22_2022_sf_ttdilep_ki/nominal/${SYS}"
    INPUT_TT="${BASEDIR_MC}/${SYS}.root"
    OUTPUT_TT="${BASEDIR_MC}/${SYS}_BDT.root"

    if [ ! -f "$INPUT_TT" ]; then
        echo "Running hadd to create ${INPUT_TT}..."
        hadd "$INPUT_TT" "${BASEDIR_MC}"/*.root
    else
        echo "${INPUT_TT} already exists. Skipping hadd."
    fi
    root -b -q "scripts/bdt_tmva/KIN_applyClassifier.C+(\"${INPUT_TT}\",\"${OUTPUT_TT}\")"
    mv "$OUTPUT_TT" "$BASEDIR_FIT/"
done

# Return to the coffea environment
conda activate btv_coffea
