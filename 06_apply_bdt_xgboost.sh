#!/usr/bin/env bash
#
# Apply pre-trained XGBoost BDT models to all ROOT files (data, MC nominal,
# MC systematics, alternative MC), producing output files with a 'kindisc'
# branch — the XGBoost equivalent of 06_apply_bdt_tmva.sh.
#
# With KINDISC_MODEL=nn (see 000_common.sh, or use 06_apply_nn_onnx.sh) the
# per-jet NN from kinfit_nn_training (ONNX) fills 'kindisc' instead, in the
# same format, into "<campaign>_<year>_nn" instead of "..._xgboost".

# ── Config ──────────────────────────────────────────────────────────────────
# CAMPAIGN=Summer22; YEAR=2022; CAMPAIGN_MC=Summer22; YEAR_MC=2022
# CAMPAIGN=Summer22EE; YEAR=2022; CAMPAIGN_MC=Summer22EE; YEAR_MC=2022
# CAMPAIGN=Summer23; YEAR=2023; CAMPAIGN_MC=Summer23; YEAR_MC=2023
# CAMPAIGN=Summer23BPix; YEAR=2023; CAMPAIGN_MC=Summer23BPix; YEAR_MC=2023
CAMPAIGN=Summer24; YEAR=2024; CAMPAIGN_MC=Summer24; YEAR_MC=2024
# CAMPAIGN=Prompt25; YEAR=2025; CAMPAIGN_MC=Prompt25; YEAR_MC=2025
# --- Run 2 UL ---
# CAMPAIGN=2016preVFP-UL; YEAR=2016; CAMPAIGN_MC=2016preVFP-UL; YEAR_MC=2016
# CAMPAIGN=2016postVFP-UL; YEAR=2016; CAMPAIGN_MC=2016postVFP-UL; YEAR_MC=2016
# CAMPAIGN=2017-UL; YEAR=2017; CAMPAIGN_MC=2017-UL; YEAR_MC=2017
# CAMPAIGN=2018-UL; YEAR=2018; CAMPAIGN_MC=2018-UL; YEAR_MC=2018

# Maximum number of concurrent local jobs (only used when USE_HTCONDOR=false)
NJOBS=${NJOBS:-4}

# Set to true to submit all jobs via HTCondor instead of running locally
USE_HTCONDOR=${USE_HTCONDOR:-true}

source 000_common.sh

# ── HTCondor path ────────────────────────────────────────────────────────────
if $USE_HTCONDOR; then
  echo ">>> Using HTCondor for BDT application …"
  export CAMPAIGN YEAR CAMPAIGN_MC YEAR_MC
  bash 06a_submit_bdt_condor.sh
  exit $?
fi

echo ">>> Running BDT application locally (NJOBS=${NJOBS}) …"

# MC sample name differs between Run 2 (13 TeV) and Run 3 (13.6 TeV)
if [[ "$CAMPAIGN_MC" == *"-UL" ]]; then
  TT_SAMPLE="TTTo2L2Nu_TuneCP5_13TeV-powheg-pythia8"
else
  TT_SAMPLE="TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8"
fi

# ── Paths ───────────────────────────────────────────────────────────────────
# APPLY_SCRIPT, APPLY_ARGS, MODEL_BASE and BASEDIR_FIT depend on KINDISC_MODEL
source scripts/nn_onnx/select_kindisc_model.sh
BASEDIR_ARRAYS_DATA="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_data_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"
BASEDIR_ARRAYS_MC="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_MC_${CAMPAIGN_MC}_${YEAR_MC}_sf_ttdilep_kin"
BASEDIR_ARRAYS_SYST="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_syst_MC_${CAMPAIGN_MC}_${YEAR_MC}_sf_ttdilep_kin"
BASEDIR_ARRAYS_MINOR="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_minor_MC_${CAMPAIGN_MC}_${YEAR_MC}_sf_ttdilep_kin"

mkdir -p "$BASEDIR_FIT"

# ── Helper: XGBoost BDT for one sample ──────────────────────────────────────
# Usage: apply_bdt  INPUT_DIR_OR_FILE  FINAL_NAME
#
# INPUT_DIR_OR_FILE can be:
#   - A directory of individual ROOT files (processed one-by-one, bypasses
#     hadd and avoids its basket-corruption issue).
#   - A single merged ROOT file (legacy; used only when individual files
#     are not available).
apply_bdt() {
  local INPUT="$1" FINAL="$2"
  local OUTPUT="${BASEDIR_FIT}/${FINAL}"

  # Skip if the final output already exists
  if [[ -f "${OUTPUT}" ]]; then
    echo "[SKIP] ${FINAL} already in ${BASEDIR_FIT}/"
    return 0
  fi

  if [[ ! -e "$INPUT" ]]; then
    echo "[ERROR] Input not found: ${INPUT}"
    return 1
  fi

  echo "[${KINDISC_MODEL}]  ${INPUT} -> ${FINAL}"
  # APPLY_ARGS is unquoted on purpose: it holds several arguments
  python "${APPLY_SCRIPT}" \
    "$INPUT" "$OUTPUT" \
    ${APPLY_ARGS}
}

# ── Throttle helper ─────────────────────────────────────────────────────────
throttle() {
  while (( $(jobs -rp | wc -l) >= NJOBS )); do
    sleep 1
  done
}

# ── Data periods ────────────────────────────────────────────────────────────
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
  PERIODS=("MuonEGRun2025C" "MuonEGRun2025D" "MuonEGRun2025E" "MuonEGRun2025F" "MuonEGRun2025G")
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
  echo "ERROR: Unknown campaign ${CAMPAIGN}"
  exit 1
fi

# ======================== Data periods ========================
for PERIOD in "${PERIODS[@]}"; do
  BASEDIR_DATA="${BASEDIR_ARRAYS_DATA}/nominal/${PERIOD}"

  throttle
  apply_bdt "$BASEDIR_DATA" "${PERIOD}_BDT.root" &
done
wait

# ======================== MC nominal ========================
BASEDIR_MC="${BASEDIR_ARRAYS_MC}/nominal/${TT_SAMPLE}"

apply_bdt "$BASEDIR_MC" "${TT_SAMPLE}_None_BDT.root"

# ======================== MC systematics ========================
# JES naming depends on the --isSyst mode used in coffea:
#   JERC_total   → JESTotalDown / JESTotalUp
#   JERC_reduced → JESRegrouped_*  (added below)
#   all          → same as JERC_reduced
# We try both JESTotal and plain JES; only existing dirs are kept.
SYSTEMATICS=("JERTotalDown" "JERTotalUp")
for _JES_PREFIX in "JESTotal" "JES"; do
  for _DIR in "${_JES_PREFIX}Down" "${_JES_PREFIX}Up"; do
    if [[ -d "${BASEDIR_ARRAYS_MC}/${_DIR}/${TT_SAMPLE}" ]]; then
      SYSTEMATICS+=("${_DIR}")
    fi
  done
done

# Regrouped JES sources
SYSTEMATICS_REGROUPED=(
  "JESRegrouped_AbsoluteDown"             "JESRegrouped_AbsoluteUp"
  "JESRegrouped_Absolute_${YEAR_MC}Down"  "JESRegrouped_Absolute_${YEAR_MC}Up"
  "JESRegrouped_BBEC1Down"                "JESRegrouped_BBEC1Up"
  "JESRegrouped_BBEC1_${YEAR_MC}Down"     "JESRegrouped_BBEC1_${YEAR_MC}Up"
  "JESRegrouped_EC2Down"                  "JESRegrouped_EC2Up"
  "JESRegrouped_EC2_${YEAR_MC}Down"       "JESRegrouped_EC2_${YEAR_MC}Up"
  "JESRegrouped_FlavorQCDDown"            "JESRegrouped_FlavorQCDUp"
  "JESRegrouped_HFDown"                   "JESRegrouped_HFUp"
  "JESRegrouped_HF_${YEAR_MC}Down"        "JESRegrouped_HF_${YEAR_MC}Up"
  "JESRegrouped_RelativeBalDown"          "JESRegrouped_RelativeBalUp"
  "JESRegrouped_RelativeSample_${YEAR_MC}Down" "JESRegrouped_RelativeSample_${YEAR_MC}Up"
)

# UES (unclustered energy scale)
SYSTEMATICS_UES=("UESDown" "UESUp")

# Only add if directories actually exist
for SYS in "${SYSTEMATICS_REGROUPED[@]}" "${SYSTEMATICS_UES[@]}"; do
  if [[ -d "${BASEDIR_ARRAYS_MC}/${SYS}/${TT_SAMPLE}" ]]; then
    SYSTEMATICS+=("$SYS")
  else
    echo "Skipping ${SYS}: directory not found in ${BASEDIR_ARRAYS_MC}/"
  fi
done

for SYS in "${SYSTEMATICS[@]}"; do
  BASEDIR_MC="${BASEDIR_ARRAYS_MC}/${SYS}/${TT_SAMPLE}"

  throttle
  apply_bdt "$BASEDIR_MC" "${TT_SAMPLE}_${SYS}_BDT.root" &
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

    if [[ ! -d "$BASEDIR_MC" ]]; then
      echo "Skipping alternative sample ${SYS}: directory not found"
      continue
    fi

    throttle
    apply_bdt "$BASEDIR_MC" "${SYS}_BDT.root" &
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
    throttle
    apply_bdt "$SAMPLE_DIR" "${SAMPLE}_BDT.root" &
  done
  wait
else
  echo "No minor-MC arrays found (${BASEDIR_ARRAYS_MINOR}/nominal); skipping minor samples."
fi

echo ""
echo "====== kindisc application (${KINDISC_MODEL}) complete ======"
echo "  Models: ${MODEL_BASE}"
echo "  Output: ${BASEDIR_FIT}/"
echo "  Files:  $(ls -1 "${BASEDIR_FIT}"/*.root 2>/dev/null | wc -l) ROOT files"
