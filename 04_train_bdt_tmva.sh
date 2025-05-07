#!/bin/bash

CAMPAIGN=Summer22

BASEDIR=/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_MC_Summer22_2022_sf_ttdilep_ki/nominal/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8/
INPUTFILE="${BASEDIR}/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8_None.root"

# only execute hadd if input file does not exist
if [ ! -f "$INPUTFILE" ]; then
    echo "Running hadd to create ${INPUTFILE}..."
    hadd "$INPUTFILE" ${BASEDIR}/*.root
else
    echo "${INPUTFILE} already exists. Skipping hadd."
fi

mkdir -p output/bdt

# need to have a clean root environment
conda deactivate

# RUN TRAINING
# a: 0 = leading jet, 1 = subleading jet, 2 = other jets
a=(0 1 2)
# a=(0)
# b: 0 = even bdt event hash, 1 = odd bdt event hash
b=(0 1)
# b=(0)
for i in ${a[@]}; do
    for j in ${b[@]}; do
        root -b -q "scripts/bdt_tmva/KIN_trainClassifier.C+(\"${INPUTFILE}\",\"${CAMPAIGN}\",${i},${j})";
    done
done

# now back with the coffea environment
conda activate btv_coffea

python3 scripts/bdt_tmva/BDT_ResponsePlotter.py ${CAMPAIGN}
