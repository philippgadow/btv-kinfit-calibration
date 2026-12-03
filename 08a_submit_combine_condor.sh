#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────
# 08a_submit_combine_condor.sh
#
# HTCondor back-end of step 08, called by 08_run_fit_combine.sh, which also
# passes all settings through the environment. One job per (WP, pT slice):
# 5 WPs × 7 slices = 35 jobs.
#
#   1. Create the datacards (skipped if all exist)
#   2. Check the CMSSW + Combine area
#   3. Write one job per bin without a result yet
#   4. Submit and wait
#   5. Collect the per-bin results → combine_results.json
#   6. Harvest, SF report, POG JSON and SF plots
# ─────────────────────────────────────────────────────────────────────────

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ── Config (from 08_run_fit_combine.sh; defaults as there) ───────────────
CAMPAIGN=Summer24
YEAR=2024
LUMI=${LUMI:-109634}
TAGGER_KEY=${TAGGER_KEY:-btagUParTAK4B}
TAGGER_SHORT=${TAGGER_SHORT:-UParTAK4B}
TAGGER_BASE=${TAGGER_BASE:-UParTAK4}
TAGGER_JSON=${TAGGER_JSON:-metadata/taggers_${CAMPAIGN}.json}
CORR_NAME=${CORR_NAME:-UParTAK4_kinfit}
NWP=${NWP:-5}
TAGGER_WPS_STR=${TAGGER_WPS_STR:-}
HDAMP_SOURCE=${HDAMP_SOURCE:-weight}
PDF_MODE=${PDF_MODE:-split}
JES_SCHEME=${JES_SCHEME:-reduced}
RUN_DIAGNOSTICS=${RUN_DIAGNOSTICS:-true}
FLOAT_NONB=${FLOAT_NONB:-true}
NONB_FLAG=""
VARIANT=""
if [[ "$FLOAT_NONB" == "true" ]]; then
  NONB_FLAG="--float-nonb"
  VARIANT="_floatnonb"   # keep floating-non-b outputs in a separate tree
fi

# Minor (non-ttbar) MC backgrounds as a fixed third process.
INCLUDE_MINOR=${INCLUDE_MINOR:-true}
MINOR_FLAG=""
if [[ "$INCLUDE_MINOR" == "true" || "$INCLUDE_MINOR" == "1" ]]; then
  MINOR_FLAG="--include-minor"
  VARIANT="${VARIANT}_minor"
fi

# XGBoost BDT or NN templates (same logic as 000_common.sh)
KINDISC_MODEL=${KINDISC_MODEL:-xgboost}
export KINDISC_MODEL
case "${KINDISC_MODEL}" in
  xgboost) KINDISC_TAG="" ;;
  nn)      KINDISC_TAG="_nn" ;;
  *) echo "ERROR: KINDISC_MODEL='${KINDISC_MODEL}' (use 'xgboost' or 'nn')" >&2; exit 1 ;;
esac

TEMPLATE_FILE="${SCRIPT_DIR}/output/fit_results/${CAMPAIGN}_${YEAR}${KINDISC_TAG}/fit_templates_${TAGGER_KEY}.root"
# VARIANT (_floatnonb, _minor) keeps the outputs of different fit options apart
DCDIR="${SCRIPT_DIR}/output/combine_datacards/${CAMPAIGN}_${YEAR}${KINDISC_TAG}/${TAGGER_KEY}${VARIANT}"
FITDIR="${SCRIPT_DIR}/output/combine_fits/${CAMPAIGN}_${YEAR}${KINDISC_TAG}/${TAGGER_KEY}${VARIANT}"
SFDIR="${SCRIPT_DIR}/output/scale_factors/${CAMPAIGN}_${YEAR}${KINDISC_TAG}/${TAGGER_SHORT}_combine${VARIANT}"
CONDOR_DIR="${SCRIPT_DIR}/output/condor_combine/${CAMPAIGN}_${YEAR}${KINDISC_TAG}/${TAGGER_KEY}${VARIANT}"

CMSSW_AREA="${SCRIPT_DIR}/cmssw_combine/CMSSW_14_1_0_pre4"
LCG_SETUP=/cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/setup.sh
LCG_PY=/cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/bin/python3

mkdir -p "$DCDIR" "$FITDIR" "$SFDIR" "$CONDOR_DIR"/{logs,jobs}

# ── Step 1: Create datacards ──────────────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 1 – Create Combine datacards"
echo "══════════════════════════════════════════════════════════════"

# Number of pT slices from the shared binning (scripts/sfb_binning.py)
N_SLICES=$("$LCG_PY" "${SCRIPT_DIR}/scripts/sfb_binning.py" --count 2>/dev/null \
           || echo 7)
N_EXPECTED=$(( NWP * N_SLICES ))
N_EXISTING=$(find "$DCDIR" -maxdepth 1 -type f -name 'datacard_wp*.txt' | wc -l)
if [[ "$N_EXISTING" -ge "$N_EXPECTED" ]]; then
  echo "  [SKIP] All $N_EXISTING datacards already exist in $DCDIR"
else
  (
    unset PYTHONHOME PYTHONPATH LD_LIBRARY_PATH ROOTSYS
    unset CMSSW_BASE CMSSW_VERSION SCRAM_ARCH CMS_PATH CMSSW_RELEASE_BASE
    unset ROOT_INCLUDE_PATH BOOST_ROOT HEPMC_ROOT
    export PATH=/usr/bin:/bin
    set +u; source "$LCG_SETUP"; set -u
    "$LCG_PY" "$SCRIPT_DIR/scripts/fit_combine/create_datacards.py" \
      -i "$TEMPLATE_FILE" \
      -t "$TAGGER_KEY" \
      -n "$NWP" \
      -l "$LUMI" \
      -o "$DCDIR" \
      --hdamp-source "$HDAMP_SOURCE" \
      --pdf-mode "$PDF_MODE" \
      --jes-scheme "$JES_SCHEME" \
      $NONB_FLAG $MINOR_FLAG
  )
fi

# ── Step 2: Check CMSSW setup ─────────────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 2 – Verify CMSSW + Combine setup"
echo "══════════════════════════════════════════════════════════════"
if [[ ! -d "${CMSSW_AREA}/src/HiggsAnalysis/CombinedLimit" ]]; then
  echo "ERROR: Combine not found in ${CMSSW_AREA}"
  echo "Run 08_run_fit_combine.sh once (its setup_combine builds CMSSW) first."
  exit 1
fi
echo "  ✓ CMSSW area: ${CMSSW_AREA}"

# ── Step 3: Build condor jobs ─────────────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 3 – Prepare condor jobs"
echo "══════════════════════════════════════════════════════════════"

DIAG_FLAG=""
if [[ "$RUN_DIAGNOSTICS" == "true" ]]; then
  DIAG_FLAG="--diagnostics"
fi

QUEUE_FILE="$CONDOR_DIR/jobs/queue.txt"
> "$QUEUE_FILE"
N_JOBS=0
N_SKIP=0

for wp in $(seq 1 $NWP); do
  for islice in $(seq 0 $(( N_SLICES - 1 )) ); do
    tag="wp${wp}_slice${islice}"
    result_file="$FITDIR/${tag}/result_${tag}.json"
    if [[ -f "$result_file" ]]; then
      (( N_SKIP++ )) || true
      continue
    fi
    JOB_FILE="$CONDOR_DIR/jobs/job_${tag}.sh"
    cat > "$JOB_FILE" <<JOBEOF
#!/bin/bash
USER_ID="\${USER:?USER is not set}"
export HOME="/afs/desy.de/user/\${USER_ID:0:1}/\${USER_ID}"
# Activate CMSSW
unset PYTHONHOME PYTHONPATH LD_LIBRARY_PATH ROOTSYS
source /cvmfs/cms.cern.ch/cmsset_default.sh
cd "${CMSSW_AREA}/src"
eval "\$(scramv1 runtime -sh)"
cd "${SCRIPT_DIR}"
echo "[\$(date)] \$(hostname): fitting $tag"
python3 scripts/fit_combine/run_combine_fit.py \\
  --wp $wp --islice $islice \\
  -d "$DCDIR" -o "$FITDIR" \\
  --nwp $NWP \\
  --hdamp-source "$HDAMP_SOURCE" \\
  --pdf-mode "$PDF_MODE" \\
  --jes-scheme "$JES_SCHEME" \
  $DIAG_FLAG
EXIT=\$?
echo "[\$(date)] exit \$EXIT"
exit \$EXIT
JOBEOF
    chmod +x "$JOB_FILE"
    echo "$JOB_FILE" >> "$QUEUE_FILE"
    (( N_JOBS++ )) || true
  done
done

echo "  New jobs : $N_JOBS"
echo "  Skipped  : $N_SKIP (results already exist)"

if [[ "$N_JOBS" -gt 0 ]]; then

# ── Step 4: Write submit file and submit ──────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 4 – Submit to HTCondor"
echo "══════════════════════════════════════════════════════════════"

cat > "$CONDOR_DIR/submit.sub" <<SUBEOF
universe      = vanilla
executable    = \$(job_script)

output        = ${CONDOR_DIR}/logs/\$(Cluster).\$(Process).out
error         = ${CONDOR_DIR}/logs/\$(Cluster).\$(Process).err
log           = ${CONDOR_DIR}/logs/condor.log

+RequestRuntime = 7200
RequestMemory   = 4000
RequestCpus     = 1

queue job_script from ${QUEUE_FILE}
SUBEOF

rm -f "$CONDOR_DIR"/logs/*.out "$CONDOR_DIR"/logs/*.err \
      "$CONDOR_DIR"/logs/condor.log 2>/dev/null || true

SUBMIT_OUT=$(condor_submit "$CONDOR_DIR/submit.sub")
echo "$SUBMIT_OUT"
CLUSTER_ID=$(echo "$SUBMIT_OUT" | grep -oP 'cluster \K[0-9]+')
echo "  Cluster $CLUSTER_ID – waiting for $N_JOBS jobs …"

# ── Step 5: Wait ──────────────────────────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 5 – Wait for jobs"
echo "══════════════════════════════════════════════════════════════"
condor_wait "$CONDOR_DIR/logs/condor.log"
echo "  All jobs finished."

# Check for failures
NFAIL=0
for errfile in "$CONDOR_DIR"/logs/*.err; do
  if [[ -s "$errfile" ]] && grep -q "Traceback\|Error:\|Exception" "$errfile" 2>/dev/null; then
    echo "  ⚠ $(basename "$errfile"):"; tail -3 "$errfile" | sed 's/^/    /'
    (( NFAIL++ )) || true
  fi
done
[[ $NFAIL -gt 0 ]] && echo "  ⚠ WARNING: $NFAIL job(s) had errors"

fi  # end N_JOBS > 0

# ── Step 6: Collect per-bin results ──────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 6 – Collect per-bin results"
echo "══════════════════════════════════════════════════════════════"

# --collect needs the CMSSW environment
if ! command -v combine &>/dev/null; then
  unset PYTHONHOME PYTHONPATH LD_LIBRARY_PATH ROOTSYS 2>/dev/null || true
  source /cvmfs/cms.cern.ch/cmsset_default.sh
  cd "${CMSSW_AREA}/src"
  eval "$(scramv1 runtime -sh)"
  cd "${SCRIPT_DIR}"
fi

python3 scripts/fit_combine/run_combine_fit.py \
  --collect \
  -d "$DCDIR" -o "$FITDIR" \
  --nwp "$NWP"

PICKLE_FILE="${FITDIR}/kindisc_${TAGGER_KEY}_fits.pck"

# ── Step 7: Harvest results ───────────────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 7 – Harvest results + generate SF report"
echo "══════════════════════════════════════════════════════════════"

# Optional one-sided systematic for bins where the fit sits at the 1/eff_b
# boundary. Format WP:SLICE:FRACTION[,...]; see .claude/notes/fit_model.md
RAILED_SYST=${RAILED_SYST:-}
RAILED_SYST_FLAG=""
if [[ -n "${RAILED_SYST}" ]]; then
  RAILED_SYST_FLAG="--railed-syst ${RAILED_SYST} --railed-syst-dir ${RAILED_SYST_DIR:-up}"
  echo ">>> Railed-bin systematic: ${RAILED_SYST} (${RAILED_SYST_DIR:-up})"
fi

python3 scripts/fit_combine/harvest_results.py \
  -i "${FITDIR}/combine_results.json" \
  -t "${TAGGER_JSON}" \
  -k "$TAGGER_KEY" \
  -o "$PICKLE_FILE" \
  $RAILED_SYST_FLAG \
  --interpolate

# Report + JSON + plots need LCG ROOT: clear the CMSSW environment first
(
  unset PYTHONHOME PYTHONPATH LD_LIBRARY_PATH ROOTSYS
  unset CMSSW_BASE CMSSW_VERSION SCRAM_ARCH CMS_PATH CMSSW_RELEASE_BASE
  unset ROOT_INCLUDE_PATH BOOST_ROOT HEPMC_ROOT
  export PATH=/usr/bin:/bin
  set +u; source "$LCG_SETUP"; set -u
  PY="$LCG_PY"
  mkdir -p "$SFDIR"

  "$PY" scripts/sf_export/createSFbSummaryReport.py \
    -i "combine:${PICKLE_FILE}" \
    -o "$SFDIR" \
    --lumi "$LUMI"

  "$PY" scripts/sf_export/csv2jsonpog.py \
    "${SFDIR}/combine_calib.csv" \
    "${SFDIR}/${CORR_NAME}_combine_v0.json" \
    --tagger "${TAGGER_BASE}" \
    --era "${YEAR}_${CAMPAIGN}" \
    --corr-name "${CORR_NAME}" \
    --version 1 \
    --eta-flow error \
    --pt-flow clamp \
    --meta-file "${TAGGER_JSON}" \
    --meta-key "${TAGGER_KEY}" \
    --fill-20-30-from-30 \
    --unc-factor 2.0 \
    --nominal-syst central

  if [[ -n "${TAGGER_WPS_STR}" ]]; then
    read -r -a WP_LABELS <<< "${TAGGER_WPS_STR}"
  else
    WP_LABELS=(L M T XT XXT)
  fi

  for wp in "${WP_LABELS[@]}"; do
    "$PY" scripts/sf_export/plot_sf_from_json.py \
      "${SFDIR}/${CORR_NAME}_combine_v0.json" \
      --out "${SFDIR}/plot_sf_${wp}.png" \
      --corr-name-contains "kinfit" \
      --wp "$wp" --flavor "5" --eta "1.2" --exclude "statistic"
  done
)

echo ""
echo "══════════════════════════════════════════════════════════════"
echo " ✓ Combine fit complete"
echo "══════════════════════════════════════════════════════════════"
echo "  Datacards : ${DCDIR}/"
echo "  Fit output: ${FITDIR}/"
echo "  SF report : ${SFDIR}/"
