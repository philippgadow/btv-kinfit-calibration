#!/usr/bin/env bash

# Run everything that needs LCG, ROOT, and the CVMFS Python inside a subshell
(
  # prevent inherited Python vars from confusing the LCG Python
  unset PYTHONHOME PYTHONPATH

  echo "Activating LCG_104, x86_64 el9 gcc13 opt ..."
  source /cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/setup.sh

  # use the LCG Python explicitly only if you actually need Python
  PY=/cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/bin/python3

  # ---------- Parallelism ----------
  # Maximum number of concurrent BDT jobs (tune to your machine / DUST I/O)
  NJOBS=${NJOBS:-4}

  # Campaign switches
  # CAMPAIGN=Summer22; YEAR=2022; CAMPAIGN_MC=Summer22; YEAR_MC=2022
  # CAMPAIGN=Summer22EE; YEAR=2022; CAMPAIGN_MC=Summer22EE; YEAR_MC=2022
  # CAMPAIGN=Summer23; YEAR=2023; CAMPAIGN_MC=Summer23; YEAR_MC=2023
  # CAMPAIGN=Summer23BPix; YEAR=2023; CAMPAIGN_MC=Summer23BPix; YEAR_MC=2023
  CAMPAIGN=Summer24; YEAR=2024; CAMPAIGN_MC=Summer24; YEAR_MC=2024
  # CAMPAIGN=Prompt25; YEAR=2025; CAMPAIGN_MC=Summer24; YEAR_MC=2024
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
  # This will define BASEDIR_ARRAYS, BASEDIR_ARRAYS_BDT and BASEDIR_BDT
  source 000_common.sh

  # ---------- Toggle: test vs production ----------
  # Comment/uncomment ONE of the two blocks below.

  ## -- Test mode (small samples, fast turnaround) --
  ## For Run 3 (non-Prompt25): use arrays_sf_ttdilep_kin_test_sfbttkinfit_run3
  ## For Prompt25:              use arrays_sf_ttdilep_kin_test_sfbttkinfit_prompt25
  # BASEDIR_ARRAYS_DATA="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_test_sfbttkinfit_prompt25"
  # BASEDIR_ARRAYS_MC="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_test_sfbttkinfit_prompt25"
  # BASEDIR_ARRAYS_SYST=""   # no alternative MC in test input
  # BDT_WEIGHTS="metadata/bdt_v00/KIN_MVA_${CAMPAIGN}_BDT"
  # BASEDIR_FIT="${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}_test"

  ## -- Production mode (full datasets) --
  BASEDIR_ARRAYS_DATA="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_data_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"
  BASEDIR_ARRAYS_MC="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"
  BASEDIR_ARRAYS_SYST="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_syst_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"
  BASEDIR_ARRAYS_MINOR="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_minor_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"
  BDT_WEIGHTS="${BASEDIR_BDT}/${CAMPAIGN}${LOWPT_TAG}/KIN_MVA_${CAMPAIGN}_BDT"
  BASEDIR_FIT="${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}${LOWPT_TAG}"

  mkdir -p "$BASEDIR_FIT"

  # ---------- Helper: hadd + BDT for one sample ----------
  # Usage: apply_bdt  INPUT_ROOT  OUTPUT_BDT  FINAL_NAME  HADD_DIR
  #   INPUT_ROOT : merged input .root (will be created by hadd if missing)
  #   OUTPUT_BDT : path where ROOT writes the _BDT.root
  #   FINAL_NAME : basename of the file once moved into BASEDIR_FIT
  #   HADD_DIR   : directory whose *.root files are merged (empty = skip hadd)
  apply_bdt() {
    local INPUT="$1" OUTPUT="$2" FINAL="$3" HADD_DIR="$4"

    # Skip if the final output already exists
    if [[ -f "${BASEDIR_FIT}/${FINAL}" ]]; then
      echo "[SKIP] ${FINAL} already in ${BASEDIR_FIT}/"
      return 0
    fi

    # hadd if the merged input does not exist yet
    if [[ ! -f "$INPUT" && -n "$HADD_DIR" ]]; then
      echo "[HADD] Creating ${INPUT} ..."
      hadd "$INPUT" "${HADD_DIR}"/*.root
    fi

    if [[ ! -f "$INPUT" ]]; then
      echo "[ERROR] Input not found: ${INPUT}"
      return 1
    fi

    echo "[BDT]  ${INPUT} -> ${FINAL}"
    root -b -q "scripts/bdt_tmva/KIN_applyClassifier.C+(\"${INPUT}\",\"${OUTPUT}\",\"${BDT_WEIGHTS}\")" \
      && mv -f "$OUTPUT" "${BASEDIR_FIT}/${FINAL}"
  }

  # ---------- Throttle helper ----------
  # Wait until the number of background jobs drops below NJOBS
  throttle() {
    while (( $(jobs -rp | wc -l) >= NJOBS )); do
      sleep 1
    done
  }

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
  elif [[ "$CAMPAIGN" == "Prompt25" ]]; then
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

  # ======================== Data periods ========================
  for PERIOD in "${PERIODS[@]}"; do
    BASEDIR_DATA="${BASEDIR_ARRAYS_DATA}/nominal/${PERIOD}"
    INPUT_DATA="${BASEDIR_DATA}/${PERIOD}.root"
    OUTPUT_DATA="${BASEDIR_DATA}/${PERIOD}_BDT.root"

    throttle
    apply_bdt "$INPUT_DATA" "$OUTPUT_DATA" "${PERIOD}_BDT.root" "$BASEDIR_DATA" &
  done
  wait

  # ======================== MC nominal ========================
  BASEDIR_MC="${BASEDIR_ARRAYS_MC}/nominal/${TT_SAMPLE}"
  INPUT_TT_NOMINAL="${BASEDIR_MC}/${TT_SAMPLE}_None.root"
  OUTPUT_TT_NOMINAL="${BASEDIR_MC}/${TT_SAMPLE}_None_BDT.root"

  apply_bdt "$INPUT_TT_NOMINAL" "$OUTPUT_TT_NOMINAL" "${TT_SAMPLE}_None_BDT.root" "$BASEDIR_MC"

  # ======================== MC systematics ========================
  # Start with JER/JES (available for all campaigns)
  SYSTEMATICS=("JERDown" "JERUp" "JESDown" "JESUp")
  # Regrouped JES sources (Run 3 production with NanoAODv15)
  SYSTEMATICS_REGROUPED=(
    "JESRegrouped_AbsoluteDown"             "JESRegrouped_AbsoluteUp"
    "JESRegrouped_Absolute_${YEAR}Down"  "JESRegrouped_Absolute_${YEAR}Up"
    "JESRegrouped_BBEC1Down"                "JESRegrouped_BBEC1Up"
    "JESRegrouped_BBEC1_${YEAR}Down"     "JESRegrouped_BBEC1_${YEAR}Up"
    "JESRegrouped_EC2Down"                  "JESRegrouped_EC2Up"
    "JESRegrouped_EC2_${YEAR}Down"       "JESRegrouped_EC2_${YEAR}Up"
    "JESRegrouped_FlavorQCDDown"            "JESRegrouped_FlavorQCDUp"
    "JESRegrouped_HFDown"                   "JESRegrouped_HFUp"
    "JESRegrouped_HF_${YEAR}Down"        "JESRegrouped_HF_${YEAR}Up"
    "JESRegrouped_RelativeBalDown"          "JESRegrouped_RelativeBalUp"
    "JESRegrouped_RelativeSample_${YEAR}Down" "JESRegrouped_RelativeSample_${YEAR}Up"
  )
  # UES (unclustered energy scale)
  SYSTEMATICS_UES=("UESDown" "UESUp")

  # Only add regrouped JES + UES if the directories actually exist
  for SYS in "${SYSTEMATICS_REGROUPED[@]}" "${SYSTEMATICS_UES[@]}"; do
    if [[ -d "${BASEDIR_ARRAYS_MC}/${SYS}/${TT_SAMPLE}" ]]; then
      SYSTEMATICS+=("$SYS")
    else
      echo "Skipping ${SYS}: directory not found in ${BASEDIR_ARRAYS_MC}/"
    fi
  done

  for SYS in "${SYSTEMATICS[@]}"; do
    BASEDIR_MC="${BASEDIR_ARRAYS_MC}/${SYS}/${TT_SAMPLE}"
    INPUT_TT="${BASEDIR_MC}/${TT_SAMPLE}_${SYS}.root"
    OUTPUT_TT="${BASEDIR_MC}/${TT_SAMPLE}_${SYS}_BDT.root"

    throttle
    apply_bdt "$INPUT_TT" "$OUTPUT_TT" "${TT_SAMPLE}_${SYS}_BDT.root" "$BASEDIR_MC" &
  done
  wait

  # ======================== Alternative MC samples ========================
  SYSTEMATICS_ALT=(
    "TTto2L2Nu_TuneCP5Up_13p6TeV_powheg-pythia8"
    "TTto2L2Nu_TuneCP5Down_13p6TeV_powheg-pythia8"
    "TTto2L2Nu_MT-175p5_TuneCP5_13p6TeV_powheg-pythia8"
    "TTto2L2Nu_MT-171p5_TuneCP5_13p6TeV_powheg-pythia8"
    "TTto2L2Nu_Hdamp-418_TuneCP5_13p6TeV_powheg-pythia8"
    "TTto2L2Nu_Hdamp-158_TuneCP5_13p6TeV_powheg-pythia8"
    "TTto2L2Nu_Par-Hdamp-158_TuneCP5_13p6TeV_powheg-pythia8"
    "TTto2L2Nu_Par-Hdamp-418_TuneCP5_13p6TeV_powheg-pythia8"
    "TTto2L2Nu_Par-MT-171p5_TuneCP5_13p6TeV_powheg-pythia8"
    "TTto2L2Nu_Par-MT-175p5_TuneCP5_13p6TeV_powheg-pythia8"
  )
  if [[ -z "$BASEDIR_ARRAYS_SYST" ]]; then
    echo "BASEDIR_ARRAYS_SYST not set, skipping alternative MC samples."
  else
    for SYS in "${SYSTEMATICS_ALT[@]}"; do
      BASEDIR_MC="${BASEDIR_ARRAYS_SYST}/nominal/${SYS}"
      INPUT_TT="${BASEDIR_MC}/${SYS}.root"
      OUTPUT_TT="${BASEDIR_MC}/${SYS}_BDT.root"

      if [[ ! -d "$BASEDIR_MC" ]]; then
        echo "Skipping alternative sample ${SYS}: directory not found"
        continue
      fi

      throttle
      apply_bdt "$INPUT_TT" "$OUTPUT_TT" "${SYS}_BDT.root" "$BASEDIR_MC" &
    done
    wait
  fi

  # ======================== Minor (non-ttbar) MC samples ========================
  # Processed by default when the minor-MC arrays are present. Each sample under
  # <minor arrays>/nominal/<SAMPLE>/ is auto-detected and augmented with kindisc.
  if [[ -d "${BASEDIR_ARRAYS_MINOR}/nominal" ]]; then
    for SAMPLE_DIR in "${BASEDIR_ARRAYS_MINOR}/nominal/"*/; do
      [[ -d "$SAMPLE_DIR" ]] || continue
      SAMPLE=$(basename "$SAMPLE_DIR")
      INPUT_MINOR="${SAMPLE_DIR}/${SAMPLE}.root"
      OUTPUT_MINOR="${SAMPLE_DIR}/${SAMPLE}_BDT.root"
      throttle
      apply_bdt "$INPUT_MINOR" "$OUTPUT_MINOR" "${SAMPLE}_BDT.root" "$SAMPLE_DIR" &
    done
    wait
  else
    echo "No minor-MC arrays found (${BASEDIR_ARRAYS_MINOR}/nominal); skipping minor samples."
  fi

  echo ""
  echo "====== Done. Output in ${BASEDIR_FIT}/ ======"
  echo "Files: $(ls -1 "${BASEDIR_FIT}"/*.root 2>/dev/null | wc -l) ROOT files"
)
