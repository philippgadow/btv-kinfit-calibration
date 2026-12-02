#!/usr/bin/env bash
#
# 06_make_templates.sh — create the fit templates (step 06)
#
# Produces the input of the data/MC plots (step 07) and of the fit (step 08):
#
#   output/fit_results/<CAMPAIGN>_<YEAR>/fit_templates_<TAGGER_KEY>.root
#
# It counts event yields, optionally computes the minor-background
# normalisation, and fills the pass/fail histograms (serially or via HTCondor).
# No fit is run here; afterwards plot the templates and run the Combine fit:
#
#   bash 07_plot_templates.sh
#   bash 08_run_fit_combine.sh
#
# The systematics options below (JES_SCHEME, PDF_MODE, INCLUDE_MINOR) decide
# which histograms are written, so the step-08 script must be configured to
# match. KINDISC_MODEL=nn uses the NN-scored arrays (see 000_common.sh).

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


  CAMPAIGN=Summer24; YEAR=2024; LUMI=109634;

  # Tagger: UParTAK4 b-tagging
  TAGGER_KEY="btagUParTAK4B"; TAGGER_JSON="metadata/taggers_${CAMPAIGN}.json"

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

  # ---------- Toggle: include minor (non-ttbar) MC backgrounds ----------
  # When true, minor backgrounds (single top, VV, semileptonic ttbar, ...) are
  # added as a fixed template in the fit, normalised relative to ttbar via
  # cross sections. Requires their BDT arrays (step 05). Set false for a
  # ttbar-only fit.
  INCLUDE_MINOR=${INCLUDE_MINOR:-true}

  # This will define BASEDIR_ARRAYS_BDT, KINDISC_MODEL and KINDISC_TAG
  source 000_common.sh

  # Scored arrays from step 05: "..._xgboost" (BDT) or "..._nn" (KINDISC_MODEL=nn)
  BASEDIR_FIT="${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}_${KINDISC_MODEL}"
  echo ">>> kindisc model: ${KINDISC_MODEL}  (scored arrays: ${BASEDIR_FIT})"

  OUTPUTDIR="output/fit_results/${CAMPAIGN}_${YEAR}${KINDISC_TAG}"
  # Scale-factor outputs are written by step 08, not here.
  mkdir -p "$BASEDIR_FIT" "$OUTPUTDIR"

  # Clean up compiled artefacts (ignore errors if globs don't match)
  rm -f scripts/sf_export/*.pcm scripts/sf_export/*.so scripts/sf_export/*.d 2>/dev/null || true

  # # Count event yields
  # # TODO: update paths in my_config.yaml
  "$PY" scripts/templates/getTotalEventWeigths.py \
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
    TT_SAMPLE="TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8"
    MINOR_ARRAYS="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_minor_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin/nominal"
    TTBAR_ARRAYS="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin/nominal/${TT_SAMPLE}"
    MINOR_NORM_YAML="${OUTPUTDIR}/minor_norm_${CAMPAIGN}_${YEAR}.yaml"
    XSEC_DIR="BTVNanoCommissioning/src/BTVNanoCommissioning/helpers"
    if [[ -d "$MINOR_ARRAYS" ]]; then
      echo ">>> Computing minor-background normalisation …"
      "$PY" scripts/templates/compute_minor_norm.py \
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
    export CAMPAIGN YEAR LUMI BASEDIR_FIT JES_SCHEME PDF_MODE INCLUDE_MINOR MINOR_NORM_YAML
    bash 06a_submit_templates_condor.sh || { echo "ERROR: HTCondor template creation failed"; exit 1; }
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
    "$PY" scripts/templates/make_templates.py \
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

  echo ""
  echo "============================================"
  echo " Templates ready:"
  echo "   ${TEMPLATE_FILE}"
  echo ""
  echo " Next: KINDISC_MODEL=${KINDISC_MODEL} bash 07_plot_templates.sh   (data/MC plots)"
  echo "       KINDISC_MODEL=${KINDISC_MODEL} bash 08_run_fit_combine.sh  (fit)"
  echo " Keep PDF_MODE / JES_SCHEME / INCLUDE_MINOR consistent with this run."
  echo "============================================"
)

