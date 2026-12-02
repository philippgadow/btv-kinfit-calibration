#!/usr/bin/env bash

# Everything that needs LCG, ROOT, and the CVMFS Python runs in a subshell
(
  set -euo pipefail

  # prevent inherited Python vars from confusing the LCG Python
  unset PYTHONHOME PYTHONPATH

  echo "Activating LCG_104, x86_64 el9 gcc13 opt ..."
  set +u
  source /cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/setup.sh
  set -u

  PY=/cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/bin/python3


  # Choose campaign, year, and lumi
  # CAMPAIGN=Summer22; YEAR=2022; LUMI=530;  # Test lumi
  # CAMPAIGN=Summer22; YEAR=2022; LUMI=7565; # Full 2022 preEE
  # CAMPAIGN=Summer22EE; YEAR=2022; LUMI=26594;
  CAMPAIGN=Summer23; YEAR=2023; LUMI=17964;
  # CAMPAIGN=Summer23BPix; YEAR=2023; LUMI=9692;
  # CAMPAIGN=Summer24; YEAR=2024; LUMI=107968;
  # CAMPAIGN=Prompt25; YEAR=2025; LUMI=110717;
  # --- Run 2 UL ---
  # CAMPAIGN=2016preVFP-UL; YEAR=2016; LUMI=19520;
  # CAMPAIGN=2016postVFP-UL; YEAR=2016; LUMI=16810;
  # CAMPAIGN=2017-UL; YEAR=2017; LUMI=41480;
  # CAMPAIGN=2018-UL; YEAR=2018; LUMI=59830;

  TAGGER_CAMPAIGN=Summer24

  # ── Tagger — uncomment ONE line ─────────────────────────────────────────────
  # b-tagging SF  (Run 2 UL — DeepJet)
  # TAGGER_KEY="btagDeepFlavB";     TAGGER_SHORT="DeepFlavB";     TAGGER_BASE="DeepFlav";  CORR_NAME="DeepFlav_kinfit";          TAGGER_JSON="metadata/taggers_${CAMPAIGN}.json";       TAGGER_MODE=btag; NWP=5; TAGGER_WPS=(L M T XT XXT)
  # b-tagging SF  (Run 3 — UParT)
  TAGGER_KEY="btagUParTAK4B";     TAGGER_SHORT="UParTAK4B";     TAGGER_BASE="UParTAK4";  CORR_NAME="UParTAK4_kinfit";          TAGGER_JSON="metadata/taggers_${TAGGER_CAMPAIGN}.json";       TAGGER_MODE=btag; NWP=5; TAGGER_WPS=(L M T XT XXT)
  # c-tagging b-efficiency  (Run 3 — UParT CvL+CvB)
  # TAGGER_KEY="btagUParTAK4CvL_CvB"; TAGGER_SHORT="UParTAK4CvL_CvB"; TAGGER_BASE="UParTAK4";  CORR_NAME="UParTAK4_ctag_beff_kinfit"; TAGGER_JSON="metadata/charm_taggers_${CAMPAIGN}.json"; TAGGER_MODE=ctag; NWP=4; TAGGER_WPS=(L M T XT)
  # ─────────────────────────────────────────────────────────────────────────────

  # ---------- Toggle: use HTCondor for template creation ----------
  # Set to true to parallelise template creation via HTCondor (DESY bird),
  # or false to run everything serially in a single process.
  USE_HTCONDOR=true

  # ---------- Toggle: JES uncertainty scheme ----------
  #   total   -> single JES nuisance (jesup/jesdn)
  #   reduced -> split nuisances from JESRegrouped_* inputs
  JES_SCHEME="reduced"

  # ---------- Toggle: PDF uncertainty scheme ----------
  #   split    -> separate PDF and alphaS nuisances (PDFup/dn, aSup/dn)
  #   combined -> single PDFaS envelope (PDFaSup/dn)
  PDF_MODE="split"

  # ---------- Toggle: BDT backend ----------
  #   tmva    -> input arrays in ${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}
  #   xgboost -> input arrays in ${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}_xgboost
  BDT_BACKEND="xgboost"

  # TODO: change path in 000_common.sh
  # This will define BASEDIR_ARRAYS_BDT
  source 000_common.sh
  if [[ "${KINDISC_MODEL}" != "xgboost" ]]; then
    echo "ERROR: 07_run_fit_roofit.sh supports only the XGBoost chain (KINDISC_MODEL=xgboost)." >&2
    echo "       For the NN use: KINDISC_MODEL=nn bash 07_make_templates.sh, then step 08." >&2
    exit 1
  fi

  # ---------- BDT input path selection ----------
  case "$BDT_BACKEND" in
    tmva)
      BASEDIR_FIT="${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}"
      ;;
    xgboost)
      BASEDIR_FIT="${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}_xgboost"
      ;;
    *)
      echo "ERROR: Unsupported BDT_BACKEND='${BDT_BACKEND}'. Use 'tmva' or 'xgboost'." >&2
      exit 1
      ;;
  esac
  echo ">>> Using BDT backend: ${BDT_BACKEND}"

  OUTPUTDIR="output/fit_results/${CAMPAIGN}_${YEAR}"
  SCALEFACTOR_DIR="output/scale_factors/${CAMPAIGN}_${YEAR}/${TAGGER_SHORT}_roofit"
  mkdir -p "$BASEDIR_FIT" "$OUTPUTDIR" "$SCALEFACTOR_DIR"

  # Clean up compiled artefacts (ignore errors if globs don't match)
  rm -f scripts/fit_roofit/*.pcm scripts/fit_roofit/*.so scripts/fit_roofit/*.d 2>/dev/null || true

  # # Count event yields
  # # TODO: update paths in my_config.yaml
  "$PY" scripts/fit_roofit/getTotalEventWeigths.py \
    "${OUTPUTDIR}/eventyields_${CAMPAIGN}_${YEAR}.yaml" \
    --config my_config.yaml \
    --jes-scheme "$JES_SCHEME"

  if $USE_HTCONDOR; then
    # ── HTCondor path: create templates in parallel, then merge ──
    echo ">>> Using HTCondor for template creation …"
    export CAMPAIGN YEAR LUMI TAGGER_MODE BASEDIR_FIT JES_SCHEME PDF_MODE TAGGER_CAMPAIGN
    bash 07a_submit_templates_condor.sh || { echo "ERROR: HTCondor template creation failed"; exit 1; }
  fi

  # Run the fit (with --recycleTemplates so it reuses existing templates
  # whether they were made by HTCondor above or by a previous serial run).
  # When USE_HTCONDOR=false and no templates exist yet, drop --recycleTemplates
  # to create them serially in-process.
  # RECYCLE_FLAG=""
  RECYCLE_FLAG="--recycleTemplates"
  if ! $USE_HTCONDOR; then    TEMPLATE_FILE="$OUTPUTDIR/fit_templates_${TAGGER_KEY}.root"
    if [[ ! -f "$TEMPLATE_FILE" ]]; then
      echo ">>> No existing templates found – will create them serially …"
      RECYCLE_FLAG=""
    fi
  fi

  "$PY" scripts/fit_roofit/Templated_btagEffFitter.py \
    --threads 2 \
    --taggers "${TAGGER_JSON}" \
    --inDir "$BASEDIR_FIT" \
    --outDir "$OUTPUTDIR" \
    --lumi "$LUMI" \
    --pdf-mode "$PDF_MODE" \
    --jes-scheme "$JES_SCHEME" \
    --evtyield_yaml "${OUTPUTDIR}/eventyields_${CAMPAIGN}_${YEAR}.yaml" $RECYCLE_FLAG
    # add --max_events 10000 to run over a subset of events for development or tutorial

  # Create SF summary, enable or disable lines per year as needed
  # "$PY" scripts/fit_roofit/createSFbSummaryReport.py -i "kin":output/fit_results/${CAMPAIGN}_${YEAR}/kindisc_btagRobustParTAK4B_fits.pck -o output/scale_factors/${CAMPAIGN}_${YEAR}/RobustParTAK4B --lumi "$LUMI"
  # "$PY" scripts/fit_roofit/createSFbSummaryReport.py -i "kin":output/fit_results/${CAMPAIGN}_${YEAR}/kindisc_btagPNetB_fits.pck -o output/scale_factors/${CAMPAIGN}_${YEAR}/PNet --lumi "$LUMI"
  "$PY" scripts/fit_roofit/createSFbSummaryReport.py \
    -i "kin":output/fit_results/${CAMPAIGN}_${YEAR}/kindisc_${TAGGER_KEY}_fits.pck \
    -o "$SCALEFACTOR_DIR" \
    --lumi "$LUMI"

  # Convert CSV to POG JSON
  "$PY" scripts/fit_roofit/csv2jsonpog.py \
    "$SCALEFACTOR_DIR/kin_calib.csv" \
    "$SCALEFACTOR_DIR/${CORR_NAME}_v0.json" \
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


  # Plot SFs for each working point defined by the active tagger
  for wp in "${TAGGER_WPS[@]}"; do
    "$PY" scripts/fit_roofit/plot_sf_from_json.py \
      "$SCALEFACTOR_DIR/${CORR_NAME}_v0.json" \
      --out "$SCALEFACTOR_DIR/plot_sf_${wp}.png" \
      --corr-name-contains "kinfit" \
      --wp "$wp" \
      --flavor "5" \
      --eta "1.2" \
      --exclude "statistic"
  done
)
