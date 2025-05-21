#!/bin/bash


# data
BASEDIR_DATA_SUMMER22C=/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_data_Summer22_2022_sf_ttdilep_ki/nominal/MuonEGRun2022C-22Sep2023-v1/
INPUT_DATA_SUMMER22C="${BASEDIR_DATA_SUMMER22C}/MuonEGRun2022C-22Sep2023-v1.root"
OUTPUT_DATA_SUMMER22C="${BASEDIR_DATA_SUMMER22C}/MuonEGRun2022C-22Sep2023-v1_BDT.root"

if [ ! -f "$INPUT_DATA_SUMMER22C" ]; then
    echo "Running hadd to create ${INPUT_DATA_SUMMER22C}..."
    hadd "$INPUT_DATA_SUMMER22C" ${BASEDIR_DATA_SUMMER22C}/*.root
else
    echo "${INPUT_DATA_SUMMER22C} already exists. Skipping hadd."
fi

BASEDIR_DATA_SUMMER22D=/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_data_Summer22_2022_sf_ttdilep_ki/nominal/MuonEGRun2022D-22Sep2023-v1/
INPUT_DATA_SUMMER22D="${BASEDIR_DATA_SUMMER22D}/MuonEGRun2022D-22Sep2023-v1.root"
OUTPUT_DATA_SUMMER22D="${BASEDIR_DATA_SUMMER22D}/MuonEGRun2022D-22Sep2023-v1_BDT.root"

if [ ! -f "$INPUT_DATA_SUMMER22D" ]; then
    echo "Running hadd to create ${INPUT_DATA_SUMMER22D}..."
    hadd "$INPUT_DATA_SUMMER22D" ${BASEDIR_DATA_SUMMER22D}/*.root
else
    echo "${INPUT_DATA_SUMMER22D} already exists. Skipping hadd."
fi

# ttbar MC nominal
BASEDIR_MC=/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_MC_Summer22_2022_sf_ttdilep_ki/nominal/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8/
INPUT_TT_NOMINAL="${BASEDIR_MC}/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8_None.root"
OUTPUT_TT_NOMINAL="${BASEDIR_MC}/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8_None_BDT.root"

if [ ! -f "$INPUT_TT_NOMINAL" ]; then
    echo "Running hadd to create ${INPUT_TT_NOMINAL}..."
    hadd "$INPUT_TT_NOMINAL" ${BASEDIR_MC}/*.root
else
    echo "${INPUT_TT_NOMINAL} already exists. Skipping hadd."
fi

# need to have a clean root environment
conda deactivate

root -b -q "scripts/bdt_tmva/KIN_applyClassifier.C+(\"${INPUT_DATA_SUMMER22C}\",\"${OUTPUT_DATA_SUMMER22C}\")";
root -b -q "scripts/bdt_tmva/KIN_applyClassifier.C+(\"${INPUT_DATA_SUMMER22D}\",\"${OUTPUT_DATA_SUMMER22D}\")";
root -b -q "scripts/bdt_tmva/KIN_applyClassifier.C+(\"${INPUT_TT_NOMINAL}\",\"${OUTPUT_TT_NOMINAL}\")";

# now back with the coffea environment
conda activate btv_coffea

# assemble files
CAMPAIGN=Summer22_2022
BASEDIR_FIT=/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays_bdt/${Summer22_2022}
mkdir -p $BASEDIR_FIT

mv ${OUTPUT_DATA_SUMMER22C} $BASEDIR_FIT/
mv ${OUTPUT_DATA_SUMMER22D} $BASEDIR_FIT/
mv ${OUTPUT_TT_NOMINAL} $BASEDIR_FIT/
