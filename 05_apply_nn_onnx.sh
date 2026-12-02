#!/usr/bin/env bash
#
# Step 05 (NN): add the score of the per-jet NN from kinfit_nn_training (ONNX)
# as branch 'kindisc' to every sample (data, nominal ttbar, its systematic
# variations, the alternative ttbar samples and the minor backgrounds).
# This is the alternative to 05_apply_bdt_xgboost.sh; the output has the same
# format, so steps 06–08 work unchanged.
#
#   input   the step-02 arrays (they carry the NN inputs jetphi, jetmass,
#           lep_*, met_*)
#   output  ${BASEDIR_ARRAYS_BDT}/Summer24_2024_nn/<sample>_BDT.root
#
# Models:
#   default    model_split0.onnx + model_split1.onnx in this directory if both
#              exist: each event is scored by the model trained on the other
#              event-number parity. Otherwise model.onnx: all events are scored
#              by one model, so its own training events are scored too (warning).
#   NN_MODEL="a.onnx [b.onnx]"   use other files
#   NN_SCALER=scaler.json        only for a model exported WITHOUT the input
#                                standardisation (see export_onnx.py --scaler-only)
# Export the models with kinfit_nn_training/export_onnx.py; it writes the
# <model>.json sidecar that declares the standardisation.
#
# Then run the next steps with the same switch:
#   KINDISC_MODEL=nn bash 06_make_templates.sh
#   KINDISC_MODEL=nn bash 07_plot_templates.sh
#   KINDISC_MODEL=nn bash 08_run_fit_combine.sh
#
# Usage:  bash 05_apply_nn_onnx.sh                          (HTCondor)
#         USE_HTCONDOR=false NJOBS=4 bash 05_apply_nn_onnx.sh   (local)

# ── Config ──────────────────────────────────────────────────────────────────
CAMPAIGN=Summer24; YEAR=2024

# Set to false to run locally instead of on HTCondor
USE_HTCONDOR=${USE_HTCONDOR:-true}
# Maximum number of concurrent local jobs (only used when USE_HTCONDOR=false)
NJOBS=${NJOBS:-4}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ── Model ───────────────────────────────────────────────────────────────────
# (resolved before the cd below, so a relative NN_MODEL / NN_SCALER is taken
# relative to the directory you run the script from)
if [[ -z "${NN_MODEL:-}" ]]; then
  if [[ -f "${SCRIPT_DIR}/model_split0.onnx" && -f "${SCRIPT_DIR}/model_split1.onnx" ]]; then
    NN_MODEL="${SCRIPT_DIR}/model_split0.onnx ${SCRIPT_DIR}/model_split1.onnx"
  else
    NN_MODEL="${SCRIPT_DIR}/model.onnx"
  fi
fi

# Check every model now, before any job is submitted, and make the paths
# absolute (the condor jobs run elsewhere). apply_kin_nn.py refuses a model
# whose sidecar <model>.json does not declare the standardisation, unless
# NN_SCALER provides it.
MODEL_FILES=""
for _m in ${NN_MODEL}; do
  if [[ ! -f "${_m}" ]]; then
    echo "ERROR: NN model not found: ${_m}" >&2
    exit 1
  fi
  if [[ -z "${NN_SCALER:-}" ]] && \
     ! grep -qs '"includes_standardization": true' "${_m%.onnx}.json"; then
    echo "ERROR: ${_m} has no ${_m%.onnx}.json sidecar declaring the feature standardisation." >&2
    echo "       Export it with kinfit_nn_training/export_onnx.py, or set NN_SCALER=<scaler.json>." >&2
    exit 1
  fi
  MODEL_FILES="${MODEL_FILES} $(realpath "${_m}")"
done
MODEL_FILES="${MODEL_FILES# }"

MODEL_LABEL="nn"
APPLY_SCRIPT="${SCRIPT_DIR}/scripts/nn_onnx/apply_kin_nn.py"
APPLY_ARGS="--model ${MODEL_FILES}"
if [[ -n "${NN_SCALER:-}" ]]; then
  APPLY_ARGS="${APPLY_ARGS} --scaler $(realpath "${NN_SCALER}")"
fi

cd "${SCRIPT_DIR}" || exit 1
source 000_common.sh

# ── Output ──────────────────────────────────────────────────────────────────
BASEDIR_FIT="${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}_nn"
CONDOR_DIR="${BASEDIR}/condor_bdt/${CAMPAIGN}_${YEAR}_nn"

echo ">>> NN models:     ${MODEL_FILES}"
echo ">>> scored arrays: ${BASEDIR_FIT}"

# ── HTCondor path ───────────────────────────────────────────────────────────
if $USE_HTCONDOR; then
  echo ">>> Using HTCondor for the NN application …"
  export CAMPAIGN YEAR MODEL_LABEL APPLY_SCRIPT APPLY_ARGS BASEDIR_FIT CONDOR_DIR
  bash 05a_submit_kindisc_condor.sh
  exit $?
fi

# ── Local path ──────────────────────────────────────────────────────────────
echo ">>> Running the NN application locally (NJOBS=${NJOBS}) …"

TT_SAMPLE="TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8"
BASEDIR_ARRAYS_DATA="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_data_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"
BASEDIR_ARRAYS_MC="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"
BASEDIR_ARRAYS_SYST="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_syst_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"
BASEDIR_ARRAYS_MINOR="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_minor_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"

mkdir -p "$BASEDIR_FIT"

# Score one sample.  Usage: apply_nn INPUT_DIR_OR_FILE OUTPUT_NAME
# INPUT is a directory of per-chunk ROOT files (processed one by one, no hadd
# needed) or a single ROOT file.
apply_nn() {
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

  echo "[nn]  ${INPUT} -> ${FINAL}"
  # APPLY_ARGS is unquoted on purpose: it holds one or two model files (+ scaler)
  python "${APPLY_SCRIPT}" "$INPUT" "$OUTPUT" ${APPLY_ARGS}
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
  apply_nn "${BASEDIR_ARRAYS_DATA}/nominal/${PERIOD}" "${PERIOD}_BDT.root" &
done
wait

# ======================== MC nominal ========================
apply_nn "${BASEDIR_ARRAYS_MC}/nominal/${TT_SAMPLE}" "${TT_SAMPLE}_None_BDT.root"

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
  apply_nn "$INPUT" "${TT_SAMPLE}_${SYS}_BDT.root" &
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
  apply_nn "$INPUT" "${SAMPLE}_BDT.root" &
done
wait

# ======================== Minor (non-ttbar) MC ========================
if [[ -d "${BASEDIR_ARRAYS_MINOR}/nominal" ]]; then
  for SAMPLE_DIR in "${BASEDIR_ARRAYS_MINOR}/nominal/"*/; do
    [[ -d "$SAMPLE_DIR" ]] || continue
    throttle
    apply_nn "$SAMPLE_DIR" "$(basename "$SAMPLE_DIR")_BDT.root" &
  done
  wait
else
  echo "No minor-MC arrays found (${BASEDIR_ARRAYS_MINOR}/nominal); skipping minor samples."
fi

echo ""
echo "====== NN application complete ======"
echo "  Models: ${MODEL_FILES}"
echo "  Output: ${BASEDIR_FIT}/"
echo "  Files:  $(ls -1 "${BASEDIR_FIT}"/*.root 2>/dev/null | wc -l) ROOT files"
echo "  Next:   KINDISC_MODEL=nn bash 06_make_templates.sh"
