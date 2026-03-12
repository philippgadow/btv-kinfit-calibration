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
  CAMPAIGN=Summer22
  YEAR=2022
  CAMPAIGN_MC=Summer22
  YEAR_MC=2022
  # CAMPAIGN=Summer22EE; YEAR=2022; CAMPAIGN_MC=Summer22EE; YEAR_MC=2022
  # CAMPAIGN=Summer23; YEAR=2023; CAMPAIGN_MC=Summer23; YEAR_MC=2023
  # CAMPAIGN=Summer23BPix; YEAR=2023; CAMPAIGN_MC=Summer23BPix; YEAR_MC=2023
  # CAMPAIGN=Summer24; YEAR=2024; CAMPAIGN_MC=Summer24; YEAR_MC=2024
  # CAMPAIGN=Winter25; YEAR=2025; CAMPAIGN_MC=Summer24; YEAR_MC=2024
  # --- Run 2 UL ---
  # CAMPAIGN=2016preVFP-UL; YEAR=2016; CAMPAIGN_MC=2016preVFP-UL; YEAR_MC=2016
  # CAMPAIGN=2016postVFP-UL; YEAR=2016; CAMPAIGN_MC=2016postVFP-UL; YEAR_MC=2016
  # CAMPAIGN=2017-UL; YEAR=2017; CAMPAIGN_MC=2017-UL; YEAR_MC=2017
  # CAMPAIGN=2018-UL; YEAR=2018; CAMPAIGN_MC=2018-UL; YEAR_MC=2018

  # MC sample name differs between Run 2 (13 TeV) and Run 3 (13.6 TeV)
  if [[ "$CAMPAIGN" == *"-UL" ]]; then
    TT_SAMPLE="TTTo2L2Nu_TuneCP5_13TeV-powheg-pythia8"
  else
    TT_SAMPLE="TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8"
  fi

  # TODO: change path in 000_common.sh
  # This will define BASEDIR_ARRAYS and BASEDIR_ARRAYS_BDT
  source 000_common.sh

  # Testing: use test arrays and BDT from metadata/bdt_v00
  BASEDIR_ARRAYS="${BASEDIR}/arrays/arrays_sf_ttdilep_kin_test_sfbttkinfit_run3"
  BDT_WEIGHTS="metadata/bdt_v00/KIN_MVA_${CAMPAIGN}_BDT"
  BASEDIR_FIT="${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}_test"
  mkdir -p "$BASEDIR_FIT"

  # Periods
  if [[ "$CAMPAIGN" == "Summer22" ]]; then
    PERIODS=("MuonEGRun2022C" "MuonEGRun2022D")
  elif [[ "$CAMPAIGN" == "Summer22EE" ]]; then
    PERIODS=("MuonEGRun2022E" "MuonEGRun2022F" "MuonEGRun2022G")
  elif [[ "$CAMPAIGN" == "Summer23" ]]; then
    PERIODS=("MuonEGRun2023C")
  elif [[ "$CAMPAIGN" == "Summer23BPix" ]]; then
    PERIODS=("MuonEGRun2023D")
  elif [[ "$CAMPAIGN" == "Summer24" ]]; then
    PERIODS=("MuonEGRun2024C" "MuonEGRun2024D" "MuonEGRun2024E" "MuonEGRun2024F" "MuonEGRun2024G" "MuonEGRun2024H" "MuonEGRun2024I")
  elif [[ "$CAMPAIGN" == "Winter25" ]]; then
    PERIODS=("MuonEGRun2025C" "MuonEGRun2025D" "MuonEGRun2025E")
  # --- Run 2 UL ---
  elif [[ "$CAMPAIGN" == "2016preVFP-UL" ]]; then
    PERIODS=("MuonEGRun2016B" "MuonEGRun2016C" "MuonEGRun2016D" "MuonEGRun2016E" "MuonEGRun2016F")
  elif [[ "$CAMPAIGN" == "2016postVFP-UL" ]]; then
    PERIODS=("MuonEGRun2016F" "MuonEGRun2016G" "MuonEGRun2016H")
  elif [[ "$CAMPAIGN" == "2017-UL" ]]; then
    PERIODS=("MuonEGRun2017B" "MuonEGRun2017C" "MuonEGRun2017D" "MuonEGRun2017E" "MuonEGRun2017F")
  elif [[ "$CAMPAIGN" == "2018-UL" ]]; then
    PERIODS=("MuonEGRun2018A" "MuonEGRun2018B" "MuonEGRun2018C" "MuonEGRun2018D")
  else
    echo "Not found..."
  fi

  for PERIOD in "${PERIODS[@]}"; do
    BASEDIR_DATA="${BASEDIR_ARRAYS}/nominal/${PERIOD}"
    INPUT_DATA="${BASEDIR_DATA}/${PERIOD}.root"
    OUTPUT_DATA="${BASEDIR_DATA}/${PERIOD}_BDT.root"

    if [[ ! -f "$INPUT_DATA" ]]; then
      echo "Running hadd to create ${INPUT_DATA} ..."
      hadd "$INPUT_DATA" "${BASEDIR_DATA}"/*.root
    else
      echo "${INPUT_DATA} already exists. Skipping hadd."
    fi

    # ROOT comes from the LCG view that we sourced above
    root -b -q "scripts/bdt_tmva/KIN_applyClassifier.C+(\"${INPUT_DATA}\",\"${OUTPUT_DATA}\",\"${BDT_WEIGHTS}\")"
    mv -f "$OUTPUT_DATA" "$BASEDIR_FIT/"
  done

  # ttbar MC nominal
  BASEDIR_MC="${BASEDIR_ARRAYS}/nominal/${TT_SAMPLE}"
  INPUT_TT_NOMINAL="${BASEDIR_MC}/${TT_SAMPLE}_None.root"
  OUTPUT_TT_NOMINAL="${BASEDIR_MC}/${TT_SAMPLE}_None_BDT.root"

  if [[ ! -f "$INPUT_TT_NOMINAL" ]]; then
    echo "Running hadd to create ${INPUT_TT_NOMINAL} ..."
    hadd "$INPUT_TT_NOMINAL" "${BASEDIR_MC}"/*.root
  else
    echo "${INPUT_TT_NOMINAL} already exists. Skipping hadd."
  fi

  root -b -q "scripts/bdt_tmva/KIN_applyClassifier.C+(\"${INPUT_TT_NOMINAL}\",\"${OUTPUT_TT_NOMINAL}\",\"${BDT_WEIGHTS}\")"
  mv -f "$OUTPUT_TT_NOMINAL" "$BASEDIR_FIT/"

  # ttbar JER and JES systematics
  SYSTEMATICS=("JERDown" "JERUp" "JESDown" "JESUp")
  for SYS in "${SYSTEMATICS[@]}"; do
    BASEDIR_MC="${BASEDIR_ARRAYS}/${SYS}/${TT_SAMPLE}"
    INPUT_TT="${BASEDIR_MC}/${TT_SAMPLE}_${SYS}.root"
    OUTPUT_TT="${BASEDIR_MC}/${TT_SAMPLE}_${SYS}_BDT.root"

    if [[ ! -f "$INPUT_TT" ]]; then
      echo "Running hadd to create ${INPUT_TT} ..."
      hadd "$INPUT_TT" "${BASEDIR_MC}"/*.root
    else
      echo "${INPUT_TT} already exists. Skipping hadd."
    fi

    root -b -q "scripts/bdt_tmva/KIN_applyClassifier.C+(\"${INPUT_TT}\",\"${OUTPUT_TT}\",\"${BDT_WEIGHTS}\")"
    mv -f "$OUTPUT_TT" "$BASEDIR_FIT/"
  done

  # ttbar alternative samples for systematics
  # NOTE: alternative MC samples are not available in test input, skipping
  exit 0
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
