#!/usr/bin/env bash
#
# 07_fit_combine.sh — Run b-tagging SF measurement using CMS Combine
#
# This script mirrors 07_run_fit.sh but replaces the custom RooFit fitter
# with CMS Combine (HiggsAnalysis/CombinedLimit).
#
# Prerequisites:
#   - Templates must already exist (run 07_run_fit.sh or 07a first)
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

# Campaign / year / lumi — uncomment the one you want
# CAMPAIGN=Summer22; YEAR=2022; LUMI=7980
# CAMPAIGN=Summer22EE; YEAR=2022; LUMI=26670
# CAMPAIGN=Summer23; YEAR=2023; LUMI=17794
# CAMPAIGN=Summer23BPix; YEAR=2023; LUMI=9451
CAMPAIGN=Summer24; YEAR=2024; LUMI=109634
# CAMPAIGN=Prompt25; YEAR=2025; LUMI=110026
TAGGER_CAMPAIGN=${TAGGER_CAMPAIGN:-Summer24}

# ── Tagger — uncomment ONE line ───────────────────────────────────────────────
# b-tagging SF  (Run 2 UL — DeepJet)
# TAGGER_KEY="btagDeepFlavB";     TAGGER_SHORT="DeepFlavB";     TAGGER_BASE="DeepFlav";  CORR_NAME="DeepFlav_kinfit";          TAGGER_JSON="metadata/taggers_${CAMPAIGN}.json";       NWP=5; TAGGER_WPS=(L M T XT XXT)
# b-tagging SF  (Run 3 — UParT)
TAGGER_KEY="btagUParTAK4B";     TAGGER_SHORT="UParTAK4B";     TAGGER_BASE="UParTAK4";  CORR_NAME="UParTAK4_kinfit";          TAGGER_JSON="metadata/taggers_${TAGGER_CAMPAIGN}.json";       NWP=5; TAGGER_WPS=(L M T XT XXT)
# c-tagging b-efficiency  (Run 3 — UParT CvL+CvB)
# TAGGER_KEY="btagUParTAK4CvL_CvB"; TAGGER_SHORT="UParTAK4CvL_CvB"; TAGGER_BASE="UParTAK4";  CORR_NAME="UParTAK4_ctag_beff_kinfit"; TAGGER_JSON="metadata/charm_taggers_${CAMPAIGN}.json"; NWP=4; TAGGER_WPS=(L M T XT)
# ──────────────────────────────────────────────────────────────────────────────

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

# Low-pT variant: adds the (15,20) and (20,30) GeV slices.
# Exported, not just assigned: create_datacards.py, run_combine_fit.py and
# harvest_results.py all import sfb_binning, which reads LOWPT from the
# ENVIRONMENT to choose the 7-bin nominal or 9-bin low-pT slicing. Without the
# export the children build only 7 slices and harvest_results dies with
# "KeyError: 7" when it looks for the two low-pT bins.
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
# Built by 07b_build_fake_templates.sh from the same-sign control region. With
# LOWPT=true the template written by step 07 is picked up automatically; an
# explicit FAKE_FILE overrides it and USE_FAKES=0 opts out. Only the low-pT
# slices carry templates, so all other slices are unaffected either way.
USE_FAKES=${USE_FAKES:-1}
if [[ -z "${FAKE_FILE+x}" && "${LOWPT}" == "true" && "$USE_FAKES" -eq 1 ]]; then
  FAKE_FILE="output/fit_results/${CAMPAIGN}_${YEAR}${KINDISC_TAG}_lowpt/fake_templates_${TAGGER_KEY}.root"
  if [[ ! -f "${FAKE_FILE}" ]]; then
    echo ">>> No fake-lepton template found; continuing without it."
    echo "    Build it with: LOWPT=true bash 07b_build_fake_templates.sh"
    FAKE_FILE=""
  fi
fi
FAKE_FILE=${FAKE_FILE:-}
FAKE_FLAG=""
if [[ -n "${FAKE_FILE}" ]]; then
  if [[ -f "${FAKE_FILE}" ]]; then
    FAKE_FLAG="--fake-file ${FAKE_FILE}"
    echo ">>> Fake-lepton template ENABLED (${FAKE_FILE})"
  else
    echo "ERROR: FAKE_FILE set but not found: ${FAKE_FILE}" >&2
    exit 1
  fi
fi

# Normalisation uncertainty on the fake template, as a fraction. Dominated by the
# OS/SS transfer factor R (assumed 1, not measured), so 50% is a deliberately
# conservative default. Enters the datacard as the "fake_norm" lnN nuisance.
FAKE_UNC=${FAKE_UNC:-0.5}
FAKE_UNC_FLAG=""
if [[ -n "${FAKE_FLAG}" ]]; then
  FAKE_UNC_FLAG="--fake-unc ${FAKE_UNC}"
fi

# ============================================================
# Paths
# ============================================================
SCRIPTDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Templates are method-independent and shared with the RooFit flow.
TEMPLATE_FILE="output/fit_results/${CAMPAIGN}_${YEAR}${KINDISC_TAG}${LOWPT_TAG}/fit_templates_${TAGGER_KEY}.root"
# The remaining outputs are Combine-specific and carry the fit VARIANT so that
# e.g. fixed vs floating non-b runs never overwrite each other.
DCDIR="output/combine_datacards/${CAMPAIGN}_${YEAR}${KINDISC_TAG}${LOWPT_TAG}/${TAGGER_KEY}${VARIANT}"
FITDIR="output/combine_fits/${CAMPAIGN}_${YEAR}${KINDISC_TAG}${LOWPT_TAG}/${TAGGER_KEY}${VARIANT}"
SFDIR="output/scale_factors/${CAMPAIGN}_${YEAR}${KINDISC_TAG}${LOWPT_TAG}/${TAGGER_SHORT}_combine${VARIANT}"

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
  echo "Run 07_run_fit.sh (or 07a) first to create templates."
  exit 1
fi

# ── Delegate to HTCondor script ───────────────────────────────────────────
if $USE_HTCONDOR; then
  echo ">>> Using HTCondor for combine fits …"
  TAGGER_WPS_STR="${TAGGER_WPS[*]}"
  # LOWPT, INCLUDE_MINOR and FAKE_FILE must be in this list: 08a re-derives its
  # own paths, slice count and flags from the environment, so omitting them makes
  # the condor flow silently fall back to a 7-bin ttbar-only fit.
  export CAMPAIGN YEAR LUMI TAGGER_KEY TAGGER_SHORT CORR_NAME NWP \
      TAGGER_BASE TAGGER_JSON TAGGER_WPS_STR LOWPT INCLUDE_MINOR FAKE_FILE FAKE_UNC RAILED_SYST RAILED_SYST_DIR \
      TAGGER_CAMPAIGN HDAMP_SOURCE PDF_MODE JES_SCHEME RUN_DIAGNOSTICS FLOAT_NONB
  setup_combine  # ensure CMSSW is built before submitting
  bash "${SCRIPTDIR}/08a_submit_combine_condor.sh"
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
    $NONB_FLAG $MINOR_FLAG $FAKE_FLAG $FAKE_UNC_FLAG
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

  "$PY" scripts/fit_roofit/createSFbSummaryReport.py \
    -i "combine:${PICKLE_FILE}" \
    -o "$SFDIR" \
    --lumi "$LUMI"

  # Convert CSV to POG JSON
  "$PY" scripts/fit_roofit/csv2jsonpog.py \
    "${SFDIR}/combine_calib.csv" \
    "${SFDIR}/${CORR_NAME}_combine_v0.json" \
    --tagger "${TAGGER_BASE}" \
    --era "${YEAR}_${CAMPAIGN}" \
    --corr-name "${CORR_NAME}" \
    --version 1 \
    --eta-flow error \
    --pt-flow clamp \
    --meta-file "metadata/taggers_${TAGGER_CAMPAIGN}.json" \
    --meta-key "${TAGGER_KEY}" \
    --fill-20-30-from-30 \
    --unc-factor 2.0 \
    --nominal-syst central

  # Plot SFs
  for wp in "${TAGGER_WPS[@]}"; do
    "$PY" scripts/fit_roofit/plot_sf_from_json.py \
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
