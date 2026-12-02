#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────
# 07a_submit_combine_condor.sh
#
# Parallelises the CMS Combine fit step via HTCondor — one job per
# (WP, pT-slice) bin (35 bins total for NWP=5, 7 slices).
#
# Steps:
#   1. Create Combine datacards from the template ROOT file (LCG ROOT, fast)
#   2. Submit one condor job per bin (each runs text2workspace + combine fits)
#   3. Wait for all jobs to finish
#   4. Collect per-bin results → combine_results.json
#   5. Harvest results → pickle
#   6. Generate SF report + JSON + plots
# ─────────────────────────────────────────────────────────────────────────

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ── Config (inherited from 07_fit_combine.sh or set defaults) ─────────────
CAMPAIGN=${CAMPAIGN:-Prompt25}
YEAR=${YEAR:-2025}
LUMI=${LUMI:-110717}
TAGGER_CAMPAIGN=${TAGGER_CAMPAIGN:-Summer24}
TAGGER_KEY=${TAGGER_KEY:-btagUParTAK4B}
TAGGER_SHORT=${TAGGER_SHORT:-UParTAK4B}
TAGGER_BASE=${TAGGER_BASE:-UParTAK4}
TAGGER_JSON=${TAGGER_JSON:-metadata/taggers_${TAGGER_CAMPAIGN}.json}
CORR_NAME=${CORR_NAME:-UParTAK4_kinfit}
NWP=${NWP:-5}
TAGGER_WPS_STR=${TAGGER_WPS_STR:-}
HDAMP_SOURCE=${HDAMP_SOURCE:-weight}
PDF_MODE=${PDF_MODE:-split}
JES_SCHEME=${JES_SCHEME:-reduced}
RUN_DIAGNOSTICS=${RUN_DIAGNOSTICS:-false}
FLOAT_NONB=${FLOAT_NONB:-false}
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

# Low-pT variant. Exported because create_datacards.py, run_combine_fit.py and
# harvest_results.py all import sfb_binning, which reads LOWPT from the
# ENVIRONMENT to choose the 7-bin nominal or 9-bin low-pT slicing.
LOWPT=${LOWPT:-false}
export LOWPT
if [[ "${LOWPT}" == "true" ]]; then
  LOWPT_TAG="_lowpt"
else
  LOWPT_TAG=""
fi

# Kinematic discriminant: XGBoost BDT or NN (KINDISC_MODEL, see 000_common.sh;
# re-derived here with the same logic because this script does not source it).
# KINDISC_TAG selects the templates of that chain and tags every output below.
KINDISC_MODEL=${KINDISC_MODEL:-xgboost}
export KINDISC_MODEL
case "${KINDISC_MODEL}" in
  xgboost) KINDISC_TAG="" ;;
  nn)      KINDISC_TAG="_nn" ;;
  *) echo "ERROR: KINDISC_MODEL='${KINDISC_MODEL}' (use 'xgboost' or 'nn')" >&2; exit 1 ;;
esac

# ---------- Data-driven fake-lepton background (low-pT slices only) ----------
USE_FAKES=${USE_FAKES:-1}
if [[ -z "${FAKE_FILE+x}" && "${LOWPT}" == "true" && "$USE_FAKES" -eq 1 ]]; then
  FAKE_FILE="${SCRIPT_DIR}/output/fit_results/${CAMPAIGN}_${YEAR}${KINDISC_TAG}_lowpt/fake_templates_${TAGGER_KEY}.root"
  [[ -f "${FAKE_FILE}" ]] || FAKE_FILE=""
fi
FAKE_FILE=${FAKE_FILE:-}
FAKE_FLAG=""
if [[ -n "${FAKE_FILE}" ]]; then
  FAKE_FLAG="--fake-file ${FAKE_FILE}"
  echo ">>> Fake-lepton template ENABLED (${FAKE_FILE})"
fi

# Normalisation uncertainty on the fake template, as a fraction. Dominated by the
# OS/SS transfer factor R (assumed 1, not measured), so 50% is a deliberately
# conservative default. Enters the datacard as the "fake_norm" lnN nuisance.
FAKE_UNC=${FAKE_UNC:-0.5}
FAKE_UNC_FLAG=""
if [[ -n "${FAKE_FLAG}" ]]; then
  FAKE_UNC_FLAG="--fake-unc ${FAKE_UNC}"
fi

# Templates are method-independent and shared with the RooFit flow.
TEMPLATE_FILE="${SCRIPT_DIR}/output/fit_results/${CAMPAIGN}_${YEAR}${KINDISC_TAG}${LOWPT_TAG}/fit_templates_${TAGGER_KEY}.root"
# The remaining outputs are Combine-specific and carry the fit VARIANT so that
# e.g. fixed vs floating non-b runs never overwrite each other.
DCDIR="${SCRIPT_DIR}/output/combine_datacards/${CAMPAIGN}_${YEAR}${KINDISC_TAG}${LOWPT_TAG}/${TAGGER_KEY}${VARIANT}"
FITDIR="${SCRIPT_DIR}/output/combine_fits/${CAMPAIGN}_${YEAR}${KINDISC_TAG}${LOWPT_TAG}/${TAGGER_KEY}${VARIANT}"
SFDIR="${SCRIPT_DIR}/output/scale_factors/${CAMPAIGN}_${YEAR}${KINDISC_TAG}${LOWPT_TAG}/${TAGGER_SHORT}_combine${VARIANT}"
CONDOR_DIR="${SCRIPT_DIR}/output/condor_combine/${CAMPAIGN}_${YEAR}${KINDISC_TAG}${LOWPT_TAG}/${TAGGER_KEY}${VARIANT}"

CMSSW_AREA="${SCRIPT_DIR}/cmssw_combine/CMSSW_14_1_0_pre4"
LCG_SETUP=/cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/setup.sh
LCG_PY=/cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/bin/python3

mkdir -p "$DCDIR" "$FITDIR" "$SFDIR" "$CONDOR_DIR"/{logs,jobs}

# ── Step 1: Create datacards ──────────────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 1 – Create Combine datacards"
echo "══════════════════════════════════════════════════════════════"

# Check if all datacards already exist
# The number of pT slices depends on LOWPT (7 nominal, 9 low-pT), so ask the
# shared binning module rather than hard-coding it -- a stale count would either
# re-create datacards needlessly or skip while some are still missing.
N_SLICES=$(LOWPT="${LOWPT}" "$LCG_PY" "${SCRIPT_DIR}/scripts/sfb_binning.py" --count 2>/dev/null \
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
      $NONB_FLAG $MINOR_FLAG $FAKE_FLAG $FAKE_UNC_FLAG
  )
fi

# ── Step 2: Check CMSSW setup ─────────────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 2 – Verify CMSSW + Combine setup"
echo "══════════════════════════════════════════════════════════════"
if [[ ! -d "${CMSSW_AREA}/src/HiggsAnalysis/CombinedLimit" ]]; then
  echo "ERROR: Combine not found in ${CMSSW_AREA}"
  echo "Run setup_combine() from 07_fit_combine.sh first."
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
  # N_SLICES, not a hard-coded 7: LOWPT adds the (15,20) and (20,30) bins, and a
  # fixed range silently drops them -- the fits then "succeed" for 35 of 45 bins
  # and harvest_results dies with KeyError on the first missing slice.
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
# run_combine_fit.py imports sfb_binning, which reads LOWPT from the environment
# to pick the 7-bin or 9-bin slicing. The worker gets a fresh environment, so
# this must be set explicitly or slices 7-8 fail with IndexError on SLICEBINS.
export LOWPT="${LOWPT}"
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

# Check that CMSSW env is active (needed for ROOT import in run_combine_fit.py)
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

# Harvest (pure Python, no ROOT needed)
# One-sided systematic for bins where the fit rails against the 1/eff_b ceiling.
# At Loose WP below 30 GeV the b-jets are ~91% tagged, leaving too few in the
# fail category for SF_b to be constrained; the fit stops at the boundary and
# reports a vanishing uncertainty. RAILED_SYST assigns a large one-sided
# uncertainty there instead, in the "up" direction because the ceiling can only
# bias the value DOWNWARD. Format: WP:SLICE:FRACTION, comma-separated.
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

# Report + JSON + plots (needs LCG ROOT)
# Unset CMSSW env vars that were injected by setup_combine to avoid
# library conflicts (e.g. CMSSW's libz vs LCG's libpng16).
# PATH must also be reset so ROOT doesn't spawn CMSSW's gnuplot binary.
(
  unset PYTHONHOME PYTHONPATH LD_LIBRARY_PATH ROOTSYS
  unset CMSSW_BASE CMSSW_VERSION SCRAM_ARCH CMS_PATH CMSSW_RELEASE_BASE
  unset ROOT_INCLUDE_PATH BOOST_ROOT HEPMC_ROOT
  export PATH=/usr/bin:/bin
  set +u; source "$LCG_SETUP"; set -u
  PY="$LCG_PY"
  mkdir -p "$SFDIR"

  "$PY" scripts/fit_roofit/createSFbSummaryReport.py \
    -i "combine:${PICKLE_FILE}" \
    -o "$SFDIR" \
    --lumi "$LUMI"

  "$PY" scripts/fit_roofit/csv2jsonpog.py \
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
  elif [[ "$NWP" -eq 4 ]]; then
    WP_LABELS=(L M T XT)
  else
    WP_LABELS=(L M T XT XXT)
  fi

  for wp in "${WP_LABELS[@]}"; do
    "$PY" scripts/fit_roofit/plot_sf_from_json.py \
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
