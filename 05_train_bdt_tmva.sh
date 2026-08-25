#!/usr/bin/env bash

# Config
# CAMPAIGN=Summer22; YEAR=2022
# CAMPAIGN=Summer22EE; YEAR=2022
# CAMPAIGN=Summer23; YEAR=2023
# CAMPAIGN=Summer23BPix; YEAR=2023
CAMPAIGN=Summer24; YEAR=2024
# CAMPAIGN=Prompt25; YEAR=2025
# --- Run 2 UL ---
# CAMPAIGN=2016preVFP-UL; YEAR=2016
# CAMPAIGN=2016postVFP-UL; YEAR=2016
# CAMPAIGN=2017-UL; YEAR=2017
# CAMPAIGN=2018-UL; YEAR=2018

# TODO: change path in 000_common.sh
# This will define BASEDIR_ARRAYS
source 000_common.sh

# MC sample name differs between Run 2 (13 TeV) and Run 3 (13.6 TeV)
if [[ "$CAMPAIGN" == *"-UL" ]]; then
  TT_SAMPLE="TTTo2L2Nu_TuneCP5_13TeV-powheg-pythia8"
else
  TT_SAMPLE="TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8"
fi

INPUTFILE="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin/nominal/${TT_SAMPLE}/${TT_SAMPLE}_None.root"
INPUTDIR_TO_HADD="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin/nominal/${TT_SAMPLE}/"
OUTDIR_BDT="${BASEDIR_BDT}/${CAMPAIGN}${LOWPT_TAG}"

# Fail early with an actionable message: the low-pT arrays only exist if step 03
# was run with SELECTION_MODIFIER="lowpt" for this campaign.
if [[ ! -d "${INPUTDIR_TO_HADD}" ]]; then
  echo "ERROR: input array directory does not exist:" >&2
  echo "  ${INPUTDIR_TO_HADD}" >&2
  if [[ "${LOWPT}" == "true" ]]; then
    echo "LOWPT=true was requested. Run step 03 with SELECTION_MODIFIER=\"lowpt\"" >&2
    echo "for ${CAMPAIGN}/${YEAR} first, or set LOWPT=false for the nominal arrays." >&2
  fi
  return 1 2>/dev/null || exit 1
fi

echo "=== TMVA BDT training ==="
echo "  Campaign: ${CAMPAIGN} (${YEAR})"
echo "  Low-pT:   ${LOWPT}"
echo "  Input:    ${INPUTDIR_TO_HADD}"
echo "  Output:   ${OUTDIR_BDT}"

# Training grid
a=(0 1 2)   # 0 = leading jet, 1 = subleading jet, 2 = other jets
b=(0 1)     # 0 = even hash, 1 = odd hash

mkdir -p "${OUTDIR_BDT}"

run_training() {
  # Create merged input if missing
  if [[ ! -f "$INPUTFILE" ]]; then
    echo "Running hadd to create ${INPUTFILE} ..."
    ls $INPUTDIR_TO_HADD/*.root
    hadd "$INPUTFILE" $INPUTDIR_TO_HADD/*.root
  else
    echo "${INPUTFILE} already exists. Skipping hadd."
  fi

  # Train
  for i in "${a[@]}"; do
    for j in "${b[@]}"; do
      root -b -q "scripts/bdt_tmva/KIN_trainClassifier.C+(\"${INPUTFILE}\",\"${CAMPAIGN}\",${i},${j},\"${OUTDIR_BDT}\")"
    done
  done
}

# Use LCG ROOT in an isolated subshell
(
# Keep Conda and stray Python vars out
if command -v conda >/dev/null 2>&1; then
    eval "$(conda shell.bash hook)"
    conda deactivate || true
fi
unset PYTHONHOME PYTHONPATH

echo "Activating LCG_104, x86_64 el9 gcc13 opt ..."
source /cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/setup.sh

run_training

PY=/cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/bin/python3

"$PY" scripts/bdt_tmva/BDT_ResponsePlotter.py "${CAMPAIGN}" --basepath "${OUTDIR_BDT}"
)

## Plot with your Coffea tools in Conda
#if command -v conda >/dev/null 2>&1; then
#  eval "$(conda shell.bash hook)"
#  conda activate btv_coffea || true
#fi
#
#python -u scripts/bdt_tmva/BDT_ResponsePlotter.py "${CAMPAIGN}"
