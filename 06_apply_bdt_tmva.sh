#!/usr/bin/env bash

# Run everything that needs LCG, ROOT, and the CVMFS Python inside a subshell
(
  # prevent inherited Python vars from confusing the LCG Python
  unset PYTHONHOME PYTHONPATH

  echo "Activating LCG_104, x86_64 el9 gcc13 opt ..."
  source /cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/setup.sh

  # use the LCG Python explicitly only if you actually need Python
  PY=/cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/bin/python3

  # Campaign switches
  CAMPAIGN=Winter25
  YEAR=2025
  CAMPAIGN_MC=Summer24
  YEAR_MC=2024

  # TODO: change path in 000_common.sh
  # This will define BASEDIR_ARRAYS and BASEDIR_ARRAYS_BDT
  source 000_common.sh
  BASEDIR_FIT="${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}"
  mkdir -p "$BASEDIR_FIT"

  # Periods
  if [[ "$CAMPAIGN" == "Summer22" ]]; then
    PERIODS=("MuonEGRun2022C-22Sep2023-v1" "MuonEGRun2022D-22Sep2023-v1")
  elif [[ "$CAMPAIGN" == "Summer24" ]]; then
    PERIODS=("MuonEGRun2024C" "MuonEGRun2024D" "MuonEGRun2024E" "MuonEGRun2024F" "MuonEGRun2024G" "MuonEGRun2024H" "MuonEGRun2024I")
  elif [[ "$CAMPAIGN" == "Winter25" ]]; then
    PERIODS=("MuonEGRun2025C" "MuonEGRun2025D" "MuonEGRun2025E")
  else
    echo "Not found..."
  fi

  for PERIOD in "${PERIODS[@]}"; do
    BASEDIR_DATA="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_data_${CAMPAIGN}_${YEAR}_sf_ttdilep_ki/nominal/${PERIOD}"
    INPUT_DATA="${BASEDIR_DATA}/${PERIOD}.root"
    OUTPUT_DATA="${BASEDIR_DATA}/${PERIOD}_BDT.root"

    if [[ ! -f "$INPUT_DATA" ]]; then
      echo "Running hadd to create ${INPUT_DATA} ..."
      hadd "$INPUT_DATA" "${BASEDIR_DATA}"/*.root
    else
      echo "${INPUT_DATA} already exists. Skipping hadd."
    fi

    # ROOT comes from the LCG view that we sourced above
    root -b -q "scripts/bdt_tmva/KIN_applyClassifier.C+(\"${INPUT_DATA}\",\"${OUTPUT_DATA}\")"
    mv -f "$OUTPUT_DATA" "$BASEDIR_FIT/"
  done

  # ttbar MC nominal
  BASEDIR_MC="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_MC_${CAMPAIGN_MC}_${YEAR_MC}_sf_ttdilep_ki/nominal/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8"
  INPUT_TT_NOMINAL="${BASEDIR_MC}/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8_None.root"
  OUTPUT_TT_NOMINAL="${BASEDIR_MC}/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8_None_BDT.root"

  if [[ ! -f "$INPUT_TT_NOMINAL" ]]; then
    echo "Running hadd to create ${INPUT_TT_NOMINAL} ..."
    hadd "$INPUT_TT_NOMINAL" "${BASEDIR_MC}"/*.root
  else
    echo "${INPUT_TT_NOMINAL} already exists. Skipping hadd."
  fi

  root -b -q "scripts/bdt_tmva/KIN_applyClassifier.C+(\"${INPUT_TT_NOMINAL}\",\"${OUTPUT_TT_NOMINAL}\")"
  mv -f "$OUTPUT_TT_NOMINAL" "$BASEDIR_FIT/"

  # ttbar JER and JES systematics
  SYSTEMATICS=("JERDown" "JERUp" "JESDown" "JESUp")
  for SYS in "${SYSTEMATICS[@]}"; do
    BASEDIR_MC="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_MC_${CAMPAIGN_MC}_${YEAR_MC}_sf_ttdilep_ki/${SYS}/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8"
    INPUT_TT="${BASEDIR_MC}/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8_${SYS}.root"
    OUTPUT_TT="${BASEDIR_MC}/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8_${SYS}_BDT.root"

    if [[ ! -f "$INPUT_TT" ]]; then
      echo "Running hadd to create ${INPUT_TT} ..."
      hadd "$INPUT_TT" "${BASEDIR_MC}"/*.root
    else
      echo "${INPUT_TT} already exists. Skipping hadd."
    fi

    root -b -q "scripts/bdt_tmva/KIN_applyClassifier.C+(\"${INPUT_TT}\",\"${OUTPUT_TT}\")"
    mv -f "$OUTPUT_TT" "$BASEDIR_FIT/"
  done

  # ttbar alternative samples for systematics
  SYSTEMATICS=("TTto2L2Nu_TuneCP5Up_13p6TeV_powheg-pythia8" "TTto2L2Nu_TuneCP5Down_13p6TeV_powheg-pythia8" "TTto2L2Nu_MT-175p5_TuneCP5_13p6TeV_powheg-pythia8" "TTto2L2Nu_MT-171p5_TuneCP5_13p6TeV_powheg-pythia8" "TTto2L2Nu_Hdamp-418_TuneCP5_13p6TeV_powheg-pythia8" "TTto2L2Nu_Hdamp-158_TuneCP5_13p6TeV_powheg-pythia8" "TTto2L2Nu_Par-Hdamp-158_TuneCP5_13p6TeV_powheg-pythia8" "TTto2L2Nu_Par-Hdamp-418_TuneCP5_13p6TeV_powheg-pythia8" "TTto2L2Nu_Par-MT-171p5_TuneCP5_13p6TeV_powheg-pythia8" "TTto2L2Nu_Par-MT-175p5_TuneCP5_13p6TeV_powheg-pythia8")
  for SYS in "${SYSTEMATICS[@]}"; do
    BASEDIR_MC="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_syst_MC_${CAMPAIGN_MC}_${YEAR_MC}_sf_ttdilep_ki/nominal/${SYS}"
    INPUT_TT="${BASEDIR_MC}/${SYS}.root"
    OUTPUT_TT="${BASEDIR_MC}/${SYS}_BDT.root"

    if [[ ! -f "$INPUT_TT" ]]; then
      echo "Running hadd to create ${INPUT_TT} ..."
      hadd "$INPUT_TT" "${BASEDIR_MC}"/*.root
    else
      echo "${INPUT_TT} already exists. Skipping hadd."
    fi

    root -b -q "scripts/bdt_tmva/KIN_applyClassifier.C+(\"${INPUT_TT}\",\"${OUTPUT_TT}\")"
    mv -f "$OUTPUT_TT" "$BASEDIR_FIT/"
  done
)
