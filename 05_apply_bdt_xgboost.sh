#!/usr/bin/env bash
#
# Step 05 (BDT): add the XGBoost BDT score as branch 'kindisc' to every sample
# (data, nominal ttbar, its systematic variations, the alternative ttbar
# samples and the minor backgrounds).
#
#   models (step 04)  ${BASEDIR_BDT}/Summer24_xgboost/
#   output            ${BASEDIR_ARRAYS_BDT}/Summer24_2024_xgboost/<sample>_BDT.root
#
# The NN alternative is 05_apply_nn_onnx.sh; it reads the same arrays and
# writes to "..._nn" instead.
#
# Usage:  bash 05_apply_bdt_xgboost.sh                          (HTCondor)
#         USE_HTCONDOR=false NJOBS=4 bash 05_apply_bdt_xgboost.sh   (local)

# ── Config ──────────────────────────────────────────────────────────────────
CAMPAIGN=Summer24; YEAR=2024

# Set to false to run locally instead of on HTCondor
USE_HTCONDOR=${USE_HTCONDOR:-true}
# Maximum number of concurrent local jobs (only used when USE_HTCONDOR=false)
NJOBS=${NJOBS:-4}

cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
source 000_common.sh
if [[ "${KINDISC_MODEL}" != "xgboost" ]]; then
  echo "ERROR: KINDISC_MODEL=${KINDISC_MODEL}; for the NN run 05_apply_nn_onnx.sh" >&2
  exit 1
fi

# ── Model ───────────────────────────────────────────────────────────────────
MODEL_DIR="${BASEDIR_BDT}/${CAMPAIGN}_xgboost"
if [[ ! -d "${MODEL_DIR}" ]]; then
  echo "ERROR: no trained BDT in ${MODEL_DIR} (run 04_train_bdt_xgboost.sh first)" >&2
  exit 1
fi
MODEL_LABEL="xgboost"
APPLY_SCRIPT="$(pwd)/scripts/bdt_xgboost/apply_kin_bdt.py"
APPLY_ARGS="--model_base ${MODEL_DIR} --campaign ${CAMPAIGN}"

# ── Output ──────────────────────────────────────────────────────────────────
BASEDIR_FIT="${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}_xgboost"
CONDOR_DIR="${BASEDIR}/condor_bdt/${CAMPAIGN}_${YEAR}"

echo ">>> XGBoost models: ${MODEL_DIR}"
echo ">>> scored arrays:  ${BASEDIR_FIT}"

# ── HTCondor path ───────────────────────────────────────────────────────────
if $USE_HTCONDOR; then
  echo ">>> Using HTCondor for the BDT application …"
  export CAMPAIGN YEAR MODEL_LABEL APPLY_SCRIPT APPLY_ARGS BASEDIR_FIT CONDOR_DIR
  bash 05a_submit_kindisc_condor.sh
  exit $?
fi

# ── Local path ──────────────────────────────────────────────────────────────
echo ">>> Running the BDT application locally (NJOBS=${NJOBS}) …"

TT_SAMPLE="TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8"
BASEDIR_ARRAYS_DATA="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_data_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"
BASEDIR_ARRAYS_MC="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"
BASEDIR_ARRAYS_SYST="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_syst_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"
BASEDIR_ARRAYS_MINOR="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_minor_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"

mkdir -p "$BASEDIR_FIT"

# Score one sample.  Usage: apply_bdt INPUT_DIR_OR_FILE OUTPUT_NAME
# INPUT is a directory of per-chunk ROOT files (processed one by one, no hadd
# needed) or a single ROOT file.
apply_bdt() {
  local INPUT="$1" FINAL="$2"
  local OUTPUT="${BASEDIR_FIT}/${FINAL}"

  if [[ -f "${OUTPUT}" ]]; then
    echo "[SKIP] ${FINAL} already in ${BASEDIR_FIT}/"
    return 0
  fi
  if [[ ! -e "$INPUT" ]]; then
    echo "[ERROR] Input not found: ${INPUT}"
    return 1
  fi

  echo "[xgboost]  ${INPUT} -> ${FINAL}"
  python "${APPLY_SCRIPT}" "$INPUT" "$OUTPUT" \
    --model_base "${MODEL_DIR}" --campaign "${CAMPAIGN}"
}

# Wait until fewer than NJOBS background jobs are running
throttle() {
  while (( $(jobs -rp | wc -l) >= NJOBS )); do
    sleep 1
  done
}

# ======================== Data ========================
PERIODS=("MuonEGRun2024C" "MuonEGRun2024D" "MuonEGRun2024E" "MuonEGRun2024F" "MuonEGRun2024G" "MuonEGRun2024H" "MuonEGRun2024I")
for PERIOD in "${PERIODS[@]}"; do
  throttle
  apply_bdt "${BASEDIR_ARRAYS_DATA}/nominal/${PERIOD}" "${PERIOD}_BDT.root" &
done
wait

# ======================== MC nominal ========================
apply_bdt "${BASEDIR_ARRAYS_MC}/nominal/${TT_SAMPLE}" "${TT_SAMPLE}_None_BDT.root"

# ======================== MC systematic variations ========================
# Only variations whose array directory exists are processed.
CANDIDATES=(
  "JERTotalDown" "JERTotalUp"
  "JESTotalDown" "JESTotalUp" "JESDown" "JESUp"
  "JESRegrouped_AbsoluteDown"              "JESRegrouped_AbsoluteUp"
  "JESRegrouped_Absolute_${YEAR}Down"      "JESRegrouped_Absolute_${YEAR}Up"
  "JESRegrouped_BBEC1Down"                 "JESRegrouped_BBEC1Up"
  "JESRegrouped_BBEC1_${YEAR}Down"         "JESRegrouped_BBEC1_${YEAR}Up"
  "JESRegrouped_EC2Down"                   "JESRegrouped_EC2Up"
  "JESRegrouped_EC2_${YEAR}Down"           "JESRegrouped_EC2_${YEAR}Up"
  "JESRegrouped_FlavorQCDDown"             "JESRegrouped_FlavorQCDUp"
  "JESRegrouped_HFDown"                    "JESRegrouped_HFUp"
  "JESRegrouped_HF_${YEAR}Down"            "JESRegrouped_HF_${YEAR}Up"
  "JESRegrouped_RelativeBalDown"           "JESRegrouped_RelativeBalUp"
  "JESRegrouped_RelativeSample_${YEAR}Down" "JESRegrouped_RelativeSample_${YEAR}Up"
  "UESDown" "UESUp"
  "ElectronScaleUp" "ElectronScaleDown" "ElectronSmearUp" "ElectronSmearDown"
  "MuonScaleUp" "MuonScaleDown" "MuonResolUp" "MuonResolDown"
)
for SYS in "${CANDIDATES[@]}"; do
  INPUT="${BASEDIR_ARRAYS_MC}/${SYS}/${TT_SAMPLE}"
  if [[ ! -d "$INPUT" ]]; then
    echo "Skipping ${SYS}: directory not found in ${BASEDIR_ARRAYS_MC}/"
    continue
  fi
  throttle
  apply_bdt "$INPUT" "${TT_SAMPLE}_${SYS}_BDT.root" &
done
wait

# ======================== Alternative ttbar samples ========================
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
for SAMPLE in "${SYSTEMATICS_ALT[@]}"; do
  INPUT="${BASEDIR_ARRAYS_SYST}/nominal/${SAMPLE}"
  if [[ ! -d "$INPUT" ]]; then
    echo "Skipping alternative sample ${SAMPLE}: directory not found"
    continue
  fi
  throttle
  apply_bdt "$INPUT" "${SAMPLE}_BDT.root" &
done
wait

# ======================== Minor (non-ttbar) MC ========================
if [[ -d "${BASEDIR_ARRAYS_MINOR}/nominal" ]]; then
  for SAMPLE_DIR in "${BASEDIR_ARRAYS_MINOR}/nominal/"*/; do
    [[ -d "$SAMPLE_DIR" ]] || continue
    throttle
    apply_bdt "$SAMPLE_DIR" "$(basename "$SAMPLE_DIR")_BDT.root" &
  done
  wait
else
  echo "No minor-MC arrays found (${BASEDIR_ARRAYS_MINOR}/nominal); skipping minor samples."
fi

echo ""
echo "====== BDT application (xgboost) complete ======"
echo "  Models: ${MODEL_DIR}"
echo "  Output: ${BASEDIR_FIT}/"
echo "  Files:  $(ls -1 "${BASEDIR_FIT}"/*.root 2>/dev/null | wc -l) ROOT files"
