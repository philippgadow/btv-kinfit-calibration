#!/usr/bin/env bash
#
# 08_run_fit_roofit.sh — b-tagging SF fit with the custom RooFit fitter (step 08)
#
# Consumes the templates created by step 07:
#
#   output/fit_results/<CAMPAIGN>_<YEAR>/fit_templates_<TAGGER_KEY>.root
#
# and produces the SF summary, POG JSON and plots. This script does NOT create
# templates — run 07_make_templates.sh first.
#
# 08_run_fit_combine.sh is the alternative backend and reads the same file.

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
  # CAMPAIGN=Summer22; YEAR=2022; LUMI=7980;  # Full 2022 preEE
  # CAMPAIGN=Summer22EE; YEAR=2022; LUMI=26670;
  # CAMPAIGN=Summer23; YEAR=2023; LUMI=17794;
  # CAMPAIGN=Summer23BPix; YEAR=2023; LUMI=9451;
  CAMPAIGN=Summer24; YEAR=2024; LUMI=109634;
  # CAMPAIGN=Prompt25; YEAR=2025; LUMI=110026;
  # --- Run 2 UL ---
  # CAMPAIGN=2016preVFP-UL; YEAR=2016; LUMI=19520;
  # CAMPAIGN=2016postVFP-UL; YEAR=2016; LUMI=16810;
  # CAMPAIGN=2017-UL; YEAR=2017; LUMI=41480;
  # CAMPAIGN=2018-UL; YEAR=2018; LUMI=59830;

  # ── Tagger — uncomment ONE line ─────────────────────────────────────────────
  # b-tagging SF  (Run 2 UL — DeepJet)
  # TAGGER_KEY="btagDeepFlavB";     TAGGER_SHORT="DeepFlavB";     TAGGER_BASE="DeepFlav";  CORR_NAME="DeepFlav_kinfit";          TAGGER_JSON="metadata/taggers_${CAMPAIGN}.json";       TAGGER_MODE=btag; NWP=5; TAGGER_WPS=(L M T XT XXT)
  # b-tagging SF  (Run 3 — UParT)
  TAGGER_KEY="btagUParTAK4B";     TAGGER_SHORT="UParTAK4B";     TAGGER_BASE="UParTAK4";  CORR_NAME="UParTAK4_kinfit";          TAGGER_JSON="metadata/taggers_${CAMPAIGN}.json";       TAGGER_MODE=btag; NWP=5; TAGGER_WPS=(L M T XT XXT)
  # c-tagging b-efficiency  (Run 3 — UParT CvL+CvB)
  # TAGGER_KEY="btagUParTAK4CvL_CvB"; TAGGER_SHORT="UParTAK4CvL_CvB"; TAGGER_BASE="UParTAK4";  CORR_NAME="UParTAK4_ctag_beff_kinfit"; TAGGER_JSON="metadata/charm_taggers_${CAMPAIGN}.json"; TAGGER_MODE=ctag; NWP=4; TAGGER_WPS=(L M T XT)
  # ─────────────────────────────────────────────────────────────────────────────

  # ---------- Systematics scheme — MUST match step 07 ----------
  # These select which systematic histograms are read back from the templates,
  # so they have to be identical to the values used in 07_make_templates.sh.
  #   JES: total   -> single JES nuisance (jesup/jesdn)
  #        reduced -> split nuisances from JESRegrouped_* inputs
  JES_SCHEME="reduced"
  #   PDF: split    -> separate PDF and alphaS nuisances (PDFup/dn, aSup/dn)
  #        combined -> single PDFaS envelope (PDFaSup/dn)
  PDF_MODE="split"

  # Minor (non-ttbar) backgrounds are baked into the templates by step 07;
  # there is no toggle here. Rerun step 07 with INCLUDE_MINOR to change it.

  source 000_common.sh

  # The 20-30 GeV SF is normally EXTRAPOLATED from the 30 GeV bin by
  # csv2jsonpog.py. In a low-pT run that bin is actually MEASURED, so the
  # extrapolation must not be applied — it would mix a synthetic bin into a
  # measured result.
  if [[ "${LOWPT}" == "true" ]]; then
    FILL2030_FLAG=""
    echo ">>> Low-pT mode: 20-30 GeV is measured, skipping --fill-20-30-from-30"
  else
    FILL2030_FLAG="--fill-20-30-from-30"
  fi

  OUTPUTDIR="output/fit_results/${CAMPAIGN}_${YEAR}${KINDISC_TAG}${LOWPT_TAG}"
  SCALEFACTOR_DIR="output/scale_factors/${CAMPAIGN}_${YEAR}${KINDISC_TAG}${LOWPT_TAG}/${TAGGER_SHORT}_roofit"
  mkdir -p "$OUTPUTDIR" "$SCALEFACTOR_DIR"

  # Clean up compiled artefacts (ignore errors if globs don't match)
  rm -f scripts/fit_roofit/*.pcm scripts/fit_roofit/*.so scripts/fit_roofit/*.d 2>/dev/null || true

  # ---------- Templates come from step 07 ----------
  TEMPLATE_FILE="$OUTPUTDIR/fit_templates_${TAGGER_KEY}.root"
  if [[ ! -f "$TEMPLATE_FILE" ]]; then
    echo "ERROR: Template file not found: $TEMPLATE_FILE"
    echo "Run 07_make_templates.sh first."
    exit 1
  fi
  echo ">>> Using templates: $TEMPLATE_FILE"

  # Run the RooFit fit over the step-07 templates. PDF_MODE / JES_SCHEME must
  # match the values used when the templates were created, since they select
  # which systematic histograms are read back.
  "$PY" scripts/fit_roofit/run_roofit_fit.py \
    --taggers "${TAGGER_JSON}" \
    --outDir "$OUTPUTDIR" \
    --lumi "$LUMI" \
    --pdf-mode "$PDF_MODE" \
    --jes-scheme "$JES_SCHEME"

  # Create SF summary, enable or disable lines per year as needed
  # "$PY" scripts/fit_roofit/createSFbSummaryReport.py -i "kin":output/fit_results/${CAMPAIGN}_${YEAR}/kindisc_btagRobustParTAK4B_fits.pck -o output/scale_factors/${CAMPAIGN}_${YEAR}/RobustParTAK4B --lumi "$LUMI"
  # "$PY" scripts/fit_roofit/createSFbSummaryReport.py -i "kin":output/fit_results/${CAMPAIGN}_${YEAR}/kindisc_btagPNetB_fits.pck -o output/scale_factors/${CAMPAIGN}_${YEAR}/PNet --lumi "$LUMI"
  "$PY" scripts/fit_roofit/createSFbSummaryReport.py \
    -i "kin":"${OUTPUTDIR}/kindisc_${TAGGER_KEY}_fits.pck" \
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
    $FILL2030_FLAG \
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

