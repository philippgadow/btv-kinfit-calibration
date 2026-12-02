#!/usr/bin/env bash
#
# 07_run_fit_combine.sh — b-tagging SF measurement with CMS Combine
#
# Fits the templates of step 06 with CMS Combine (HiggsAnalysis/CombinedLimit).
#
# Prerequisites:
#   - Templates must already exist (run 06_make_templates.sh first)
#   - CMSSW + Combine must be available (set up below)
#
# Steps:
#   1. Create Combine datacards from the template ROOT file
#   2. Run Combine fits for all WP × pT bins
#   3. Harvest results into the same pickle format used by createSFbSummaryReport
#   4. Generate the SF summary report + JSON + plots
#

# ============================================================
# Configuration
# ============================================================

CAMPAIGN=Summer24; YEAR=2024; LUMI=109634

# Tagger: UParTAK4 b-tagging
TAGGER_KEY="btagUParTAK4B";     TAGGER_SHORT="UParTAK4B";     TAGGER_BASE="UParTAK4";  CORR_NAME="UParTAK4_kinfit";          TAGGER_JSON="metadata/taggers_${CAMPAIGN}.json";       NWP=5; TAGGER_WPS=(L M T XT XXT)

# Run FitDiagnostics for pre/post-fit plots. This writes fitDiagnostics.*.root
# per (WP, slice) carrying shapes_prefit / shapes_fit_s, which
# scripts/fit_combine/plot_postfit.py turns into stacked data/MC comparisons.
# Costs one extra fit per bin; set false to skip.
RUN_DIAGNOSTICS=${RUN_DIAGNOSTICS:-true}

# Use HTCondor for parallelisation (one job per WP×slice bin)
USE_HTCONDOR=${USE_HTCONDOR:-true}

# hdamp and PDF treatment (must match template creation)
HDAMP_SOURCE=${HDAMP_SOURCE:-weight}
PDF_MODE=${PDF_MODE:-split}
JES_SCHEME=${JES_SCHEME:-reduced}

# Let the non-b (c+light) normalisation float in the fit (SF_nonb rateParam).
# Off by default (non-b fixed to MC); set FLOAT_NONB=true to test its impact.
FLOAT_NONB=${FLOAT_NONB:-true}
NONB_FLAG=""
VARIANT=""
if [[ "$FLOAT_NONB" == "true" ]]; then
  NONB_FLAG="--float-nonb"
  VARIANT="_floatnonb"   # keep floating-non-b outputs in a separate tree
fi

# Include the minor (non-ttbar) MC backgrounds as a fixed third process.
INCLUDE_MINOR=${INCLUDE_MINOR:-true}
MINOR_FLAG=""
if [[ "$INCLUDE_MINOR" == "true" || "$INCLUDE_MINOR" == "1" ]]; then
  MINOR_FLAG="--include-minor"
  VARIANT="${VARIANT}_minor"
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

# ============================================================
# Paths
# ============================================================
SCRIPTDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TEMPLATE_FILE="output/fit_results/${CAMPAIGN}_${YEAR}${KINDISC_TAG}/fit_templates_${TAGGER_KEY}.root"
# The remaining outputs are Combine-specific and carry the fit VARIANT so that
# e.g. fixed vs floating non-b runs never overwrite each other.
DCDIR="output/combine_datacards/${CAMPAIGN}_${YEAR}${KINDISC_TAG}/${TAGGER_KEY}${VARIANT}"
FITDIR="output/combine_fits/${CAMPAIGN}_${YEAR}${KINDISC_TAG}/${TAGGER_KEY}${VARIANT}"
SFDIR="output/scale_factors/${CAMPAIGN}_${YEAR}${KINDISC_TAG}/${TAGGER_SHORT}_combine${VARIANT}"

# ============================================================
# Environment: CMSSW + Combine
# ============================================================
# Option A: Use existing CMSSW area with Combine installed
# Option B: Set up a fresh CMSSW area (first-time only)

CMSSW_AREA="${SCRIPTDIR}/cmssw_combine/CMSSW_14_1_0_pre4"

setup_combine() {
  if [[ -d "${CMSSW_AREA}/src/HiggsAnalysis/CombinedLimit" ]]; then
    echo ">>> Using existing Combine installation in ${CMSSW_AREA}"
  else
    echo ">>> Setting up CMSSW + Combine in ${CMSSW_AREA} ..."
    local BASE_DIR="$(dirname "${CMSSW_AREA}")"
    mkdir -p "${BASE_DIR}"
    cd "${BASE_DIR}"

    # Use a recent CMSSW release compatible with el9
    source /cvmfs/cms.cern.ch/cmsset_default.sh
    scram project CMSSW CMSSW_14_1_0_pre4
    cd CMSSW_14_1_0_pre4/src
    eval "$(scramv1 runtime -sh)"

    # Clone Combine
    git clone https://github.com/cms-analysis/HiggsAnalysis-CombinedLimit.git \
      HiggsAnalysis/CombinedLimit -b v10.0.2
    # Clone CombineHarvester (optional, for PostFitShapes)
    git clone https://github.com/cms-analysis/CombineHarvester.git \
      CombineHarvester -b v3.0.0

    scram b -j 4
    cd "${SCRIPTDIR}"
  fi

  # Activate CMSSW environment (clear LCG remnants first)
  unset PYTHONHOME PYTHONPATH LD_LIBRARY_PATH ROOTSYS
  cd "${CMSSW_AREA}/src"
  source /cvmfs/cms.cern.ch/cmsset_default.sh
  eval "$(scramv1 runtime -sh)"
  cd "${SCRIPTDIR}"
  COMB_VER=$(combine -h 2>&1 | grep -m1 '<<< v' | sed -E 's/.*<<< (v[^> ]+).*/\1/' || true)
  [[ -z "$COMB_VER" ]] && COMB_VER="unknown"
  echo ">>> Combine version: ${COMB_VER}"
}

# ============================================================
# Main
# ============================================================

echo "============================================"
echo " b-tagging SF measurement with CMS Combine"
echo " Campaign: ${CAMPAIGN}  Year: ${YEAR}"
echo " Tagger:   ${TAGGER_KEY}"
echo " Lumi:     ${LUMI} pb^-1"
echo "============================================"

# Check that templates exist
if [[ ! -f "$TEMPLATE_FILE" ]]; then
  echo "ERROR: Template file not found: $TEMPLATE_FILE"
  echo "Run 06_make_templates.sh first to create templates."
  exit 1
fi

# ── Delegate to HTCondor script ───────────────────────────────────────────
if $USE_HTCONDOR; then
  echo ">>> Using HTCondor for combine fits …"
  TAGGER_WPS_STR="${TAGGER_WPS[*]}"
  # INCLUDE_MINOR must be in this list: 08a re-derives its own paths and flags
  # from the environment, so omitting it makes the condor flow silently fall
  # back to a ttbar-only fit.
  export CAMPAIGN YEAR LUMI TAGGER_KEY TAGGER_SHORT CORR_NAME NWP \
      TAGGER_BASE TAGGER_JSON TAGGER_WPS_STR INCLUDE_MINOR RAILED_SYST RAILED_SYST_DIR \
      HDAMP_SOURCE PDF_MODE JES_SCHEME RUN_DIAGNOSTICS FLOAT_NONB
  setup_combine  # ensure CMSSW is built before submitting
  bash "${SCRIPTDIR}/07a_submit_combine_condor.sh"
  exit $?
fi

LCG_SETUP=/cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/setup.sh
LCG_PY=/cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/bin/python3

# ----------------------------------------------------------
# Step 1: Create datacards (needs ROOT → LCG env)
# ----------------------------------------------------------
echo ""
echo ">>> Step 1: Creating Combine datacards ..."
(
  unset PYTHONHOME PYTHONPATH LD_LIBRARY_PATH ROOTSYS
  unset CMSSW_BASE CMSSW_VERSION SCRAM_ARCH CMS_PATH CMSSW_RELEASE_BASE
  unset ROOT_INCLUDE_PATH BOOST_ROOT HEPMC_ROOT
  export PATH=/usr/bin:/bin
  set +u; source "$LCG_SETUP"; set -u
  "$LCG_PY" scripts/fit_combine/create_datacards.py \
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

# ----------------------------------------------------------
# Step 2: Run Combine fits (needs CMSSW env)
# ----------------------------------------------------------
echo ""
echo ">>> Step 2: Running Combine fits ..."
setup_combine
DIAG_FLAG=""
if $RUN_DIAGNOSTICS; then
  DIAG_FLAG="--diagnostics"
fi
python3 scripts/fit_combine/run_combine_fit.py \
  -d "$DCDIR" \
  -o "$FITDIR" \
  --nwp "$NWP" \
  --hdamp-source "$HDAMP_SOURCE" \
  --pdf-mode "$PDF_MODE" \
  --jes-scheme "$JES_SCHEME" \
  $DIAG_FLAG

# Recompute syst impacts via pure-Python exclusive-impact method
# (avoids profiling inflation when Combine NPs absorb Gaussian-penalty shifts)
echo ""
echo ">>> Step 2b: Recomputing systematic impacts (exclusive-impact method) ..."
python3 scripts/fit_combine/compute_syst_impacts.py \
  --dcdir "$DCDIR" \
  --fitdir "$FITDIR" \
  --nwp "$NWP"

# ----------------------------------------------------------
# Step 2c: Create prefit/postfit plots from FitDiagnostics
# ----------------------------------------------------------
if $RUN_DIAGNOSTICS; then
  echo ""
  echo ">>> Step 2c: Creating prefit/postfit plots ..."
  (
    unset PYTHONHOME PYTHONPATH LD_LIBRARY_PATH ROOTSYS
    unset CMSSW_BASE CMSSW_VERSION SCRAM_ARCH CMS_PATH CMSSW_RELEASE_BASE
    unset ROOT_INCLUDE_PATH BOOST_ROOT HEPMC_ROOT
    export PATH=/usr/bin:/bin
    set +u; source "$LCG_SETUP"; set -u
    "$LCG_PY" scripts/fit_combine/plot_postfit.py \
      -i "$FITDIR" \
      -o "${FITDIR}/postfit_plots" \
      --prefit \
      --format pdf
  )
fi

# ----------------------------------------------------------
# Step 3: Harvest results into pickle (pure Python, no ROOT)
# ----------------------------------------------------------
echo ""
echo ">>> Step 3: Harvesting results ..."
PICKLE_FILE="${FITDIR}/kindisc_${TAGGER_KEY}_fits.pck"
python3 scripts/fit_combine/harvest_results.py \
  -i "${FITDIR}/combine_results.json" \
  -t "${TAGGER_JSON}" \
  -k "$TAGGER_KEY" \
  -o "$PICKLE_FILE" \
  --interpolate

# ----------------------------------------------------------
# Step 4: Generate report (needs ROOT → LCG env)
# ----------------------------------------------------------
echo ""
echo ">>> Step 4: Generating SF summary report ..."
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

  # Convert CSV to POG JSON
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

  # Plot SFs
  for wp in "${TAGGER_WPS[@]}"; do
    "$PY" scripts/sf_export/plot_sf_from_json.py \
      "${SFDIR}/${CORR_NAME}_combine_v0.json" \
      --out "${SFDIR}/plot_sf_${wp}.png" \
      --corr-name-contains "kinfit" \
      --wp "$wp" \
      --flavor "5" \
      --eta "1.2" \
      --exclude "statistic"
  done
)

echo ""
echo "============================================"
echo " Done! Results in:"
echo "   Datacards:  ${DCDIR}/"
echo "   Fit output: ${FITDIR}/"
echo "   SF report:  ${SFDIR}/"
echo "============================================"
