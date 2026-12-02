#!/usr/bin/env bash
#
# 07_make_templates.sh — create the fit templates (step 07)
#
# Produces the single, fit-method-independent input for step 08:
#
#   output/fit_results/<CAMPAIGN>_<YEAR>/fit_templates_<TAGGER_KEY>.root
#
# It counts event yields, optionally computes the minor-background
# normalisation, and fills the pass/fail histograms (serially or via HTCondor).
# No fit is run here — afterwards choose ONE step-08 backend:
#
#   bash 08_run_fit_roofit.sh     (custom RooFit fitter)
#   bash 08_run_fit_combine.sh    (CMS Combine)
#
# The systematics options below (JES_SCHEME, PDF_MODE, INCLUDE_MINOR) decide
# which histograms are written, so the step-08 script must be configured to
# match.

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
  #   nn      -> input arrays in ${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}_nn
  # Default: KINDISC_MODEL from 000_common.sh (xgboost unless KINDISC_MODEL=nn).
  # Select the NN with KINDISC_MODEL=nn, not BDT_BACKEND=nn: KINDISC_MODEL also
  # tags the outputs here and in steps 07b/08, so the chains cannot mix.
  BDT_BACKEND="${BDT_BACKEND:-}"

  # ---------- Toggle: include minor (non-ttbar) MC backgrounds ----------
  # When true, minor backgrounds (single top, VV, semileptonic ttbar, ...) are
  # added as a fixed template in the fit, normalised relative to ttbar via
  # cross sections. Requires their BDT arrays (step 06). Set false for a
  # ttbar-only fit.
  INCLUDE_MINOR=${INCLUDE_MINOR:-true}

  # TODO: change path in 000_common.sh
  # This will define BASEDIR_ARRAYS_BDT
  source 000_common.sh
  BDT_BACKEND="${BDT_BACKEND:-${KINDISC_MODEL}}"
  if { [[ "$BDT_BACKEND" == "nn" ]] && [[ "$KINDISC_MODEL" != "nn" ]]; } || \
     { [[ "$BDT_BACKEND" != "nn" ]] && [[ "$KINDISC_MODEL" == "nn" ]]; }; then
    echo "ERROR: BDT_BACKEND='${BDT_BACKEND}' but KINDISC_MODEL='${KINDISC_MODEL}'." >&2
    echo "       Select the NN with KINDISC_MODEL=nn only (it also tags the outputs)." >&2
    exit 1
  fi

  # ---------- BDT input path selection ----------
  case "$BDT_BACKEND" in
    tmva)
      BASEDIR_FIT="${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}${LOWPT_TAG}"
      ;;
    xgboost)
      BASEDIR_FIT="${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}_xgboost${LOWPT_TAG}"
      ;;
    nn)
      BASEDIR_FIT="${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}_nn${LOWPT_TAG}"
      ;;
    *)
      echo "ERROR: Unsupported BDT_BACKEND='${BDT_BACKEND}'. Use 'tmva', 'xgboost' or 'nn'." >&2
      exit 1
      ;;
  esac
  echo ">>> Using BDT backend: ${BDT_BACKEND}"

  OUTPUTDIR="output/fit_results/${CAMPAIGN}_${YEAR}${KINDISC_TAG}${LOWPT_TAG}"
  # Scale-factor outputs are written by step 08, not here.
  mkdir -p "$BASEDIR_FIT" "$OUTPUTDIR"

  # Clean up compiled artefacts (ignore errors if globs don't match)
  rm -f scripts/fit_roofit/*.pcm scripts/fit_roofit/*.so scripts/fit_roofit/*.d 2>/dev/null || true

  # # Count event yields
  # # TODO: update paths in my_config.yaml
  "$PY" scripts/fit_roofit/getTotalEventWeigths.py \
    "${OUTPUTDIR}/eventyields_${CAMPAIGN}_${YEAR}.yaml" \
    --config my_config.yaml \
    --jes-scheme "$JES_SCHEME"

  # ---------- Minor (non-ttbar) background normalisation ----------
  # Compute per-sample s_m = (xsec_m/sumw_m)/(xsec_tt/sumw_tt) so minor MC can
  # enter the fit as a fixed template at the correct level relative to ttbar.
  MINOR_NORM_ARG=""
  # Keep the USER's request (set above, default true) separate from the flag
  # exported to the workers. Assigning INCLUDE_MINOR=0 here previously clobbered
  # the request before the test below could read it, so the branch was
  # unreachable and every run silently produced a ttbar-only template file —
  # even though the output directory is named "..._minor".
  MINOR_REQUESTED="$INCLUDE_MINOR"
  export INCLUDE_MINOR=0
  if [[ "$MINOR_REQUESTED" == "true" || "$MINOR_REQUESTED" == "1" ]]; then
    if [[ "$CAMPAIGN" == *"-UL" ]]; then
      TT_SAMPLE="TTTo2L2Nu_TuneCP5_13TeV-powheg-pythia8"
    else
      TT_SAMPLE="TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8"
    fi
    MINOR_ARRAYS="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_minor_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin/nominal"
    TTBAR_ARRAYS="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin/nominal/${TT_SAMPLE}"
    MINOR_NORM_YAML="${OUTPUTDIR}/minor_norm_${CAMPAIGN}_${YEAR}.yaml"
    XSEC_DIR="BTVNanoCommissioning/src/BTVNanoCommissioning/helpers"
    if [[ -d "$MINOR_ARRAYS" ]]; then
      echo ">>> Computing minor-background normalisation …"
      "$PY" scripts/fit_roofit/compute_minor_norm.py \
        --minor-arrays "$MINOR_ARRAYS" \
        --ttbar-arrays "$TTBAR_ARRAYS" \
        --tt-sample "$TT_SAMPLE" \
        --xsection "${XSEC_DIR}/xsection.py" "${XSEC_DIR}/xsection_13TeV.py" \
        --out "$MINOR_NORM_YAML"
      export INCLUDE_MINOR=1
      export MINOR_NORM_YAML
      MINOR_NORM_ARG="--minor_norm_yaml ${MINOR_NORM_YAML}"
      echo ">>> Minor backgrounds ENABLED (${MINOR_NORM_YAML})"
    else
      echo ">>> INCLUDE_MINOR requested but minor arrays not found: ${MINOR_ARRAYS}"
      echo ">>> Proceeding WITHOUT minor backgrounds."
    fi
  else
    echo ">>> Minor backgrounds DISABLED (ttbar-only fit)."
  fi

  if $USE_HTCONDOR; then
    # ── HTCondor path: create templates in parallel, then merge ──
    echo ">>> Using HTCondor for template creation …"
    export CAMPAIGN YEAR LUMI TAGGER_MODE BASEDIR_FIT JES_SCHEME PDF_MODE INCLUDE_MINOR MINOR_NORM_YAML
    bash 07a_submit_templates_condor.sh || { echo "ERROR: HTCondor template creation failed"; exit 1; }
  fi

  # ---------- Serial template creation (when not using HTCondor) ----------
  # The HTCondor branch above already produced (and merged) the templates, so
  # there is nothing left to do here in that case.
  TEMPLATE_FILE="$OUTPUTDIR/fit_templates_${TAGGER_KEY}.root"
  if $USE_HTCONDOR; then
    if [[ -f "$TEMPLATE_FILE" ]]; then
      echo ">>> Templates ready: $TEMPLATE_FILE"
    else
      echo "ERROR: HTCondor finished but no template file at $TEMPLATE_FILE"
      exit 1
    fi
  else
    # --recycleTemplates makes this a no-op if the templates already exist;
    # delete the file (or drop the flag) to force a rebuild.
    echo ">>> Creating templates serially …"
    "$PY" scripts/fit_roofit/make_templates.py \
      --threads 2 \
      --taggers "${TAGGER_JSON}" \
      --inDir "$BASEDIR_FIT" \
      --outDir "$OUTPUTDIR" \
      --lumi "$LUMI" \
      --pdf-mode "$PDF_MODE" \
      --jes-scheme "$JES_SCHEME" \
      --evtyield_yaml "${OUTPUTDIR}/eventyields_${CAMPAIGN}_${YEAR}.yaml" \
      $MINOR_NORM_ARG --recycleTemplates
      # add --max_events 10000 to run over a subset of events for development or tutorial
  fi

  # ---------- Data-driven fake-lepton templates (low-pT only) ----------
  # Built from the same-sign control region produced by step 03 (LOWPT=true) and
  # scored by step 06. Only the low-pT slices get templates, so this is a no-op
  # for a nominal run. Failure is non-fatal: the fit simply runs without them.
  FAKE_TEMPLATE=""
  if [[ "${LOWPT}" == "true" && "${BUILD_FAKES:-1}" -eq 1 ]]; then
    echo ""
    echo "============================================"
    echo " Building data-driven fake-lepton templates"
    echo "============================================"
    # Pass the campaign/tagger settings through explicitly: 07b re-derives its
    # own defaults otherwise, which could silently disagree with this run.
    if CAMPAIGN="$CAMPAIGN" YEAR="$YEAR" LUMI="$LUMI" \
       TAGGER_KEY="$TAGGER_KEY" TAGGER_JSON="$TAGGER_JSON" LOWPT=true \
       bash 07b_build_fake_templates.sh; then
      FAKE_TEMPLATE="output/fit_results/${CAMPAIGN}_${YEAR}${KINDISC_TAG}_lowpt/fake_templates_${TAGGER_KEY}.root"
    else
      echo ">>> [WARN] fake-template build failed; step 08 will run without them"
    fi
  fi

  echo ""
  echo "============================================"
  echo " Templates ready:"
  echo "   ${TEMPLATE_FILE}"
  if [[ -n "$FAKE_TEMPLATE" ]]; then
    echo "   ${FAKE_TEMPLATE}   (fake-lepton, low-pT slices)"
  fi
  echo ""
  echo " Next: run ONE of the step-08 fits"
  echo "   bash 08_run_fit_roofit.sh    (RooFit)"
  echo "   bash 08_run_fit_combine.sh   (CMS Combine)"
  echo " Keep PDF_MODE / JES_SCHEME / INCLUDE_MINOR consistent with this run."
  if [[ -n "$FAKE_TEMPLATE" ]]; then
    echo ""
    echo " To include the fake-lepton background:"
    echo "   FAKE_FILE=${FAKE_TEMPLATE} LOWPT=true KINDISC_MODEL=${KINDISC_MODEL} bash 08_run_fit_combine.sh"
  fi
  echo "============================================"
)

