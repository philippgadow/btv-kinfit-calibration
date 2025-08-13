#!/bin/bash

# CAMPAIGN=Summer22
# YEAR=2022

CAMPAIGN=Summer24
YEAR=2024


BASEDIR=/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_ki/nominal/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8/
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

# on lxplus activate a LCG environment to get a suitable ROOT version
if [[ $(hostname) == *"lxplus"* ]]; then
    echo "Running on lxplus, activating LCG environment..."
    source /cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/setup.sh
else
    echo "Not on lxplus, assuming conda environment is already activated."
fi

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
