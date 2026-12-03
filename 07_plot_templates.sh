#!/usr/bin/env bash
#
# 07_plot_templates.sh — data/MC plots of the kinematic discriminant (step 07)
#
# Draws the templates of step 06 before the fit: per pT slice for all jets,
# and per working point and pT slice for jets that pass / fail the working
# point (in the 2 | 3 | >=4 jets blocks that enter the fit). The MC is stacked
# by jet flavour and normalised to data as in the fit; the band shows the
# shape systematics. See scripts/templates/plot_templates.py.
#
#   input   output/fit_results/Summer24_2024[_nn]/fit_templates_btagUParTAK4B.root
#   output  output/plots/kindisc_datamc/Summer24_2024[_nn]/
#             kindisc_inclusive_slice<i>.png, kindisc_<WP>_slice<i>.png
#             and one multi-page PDF per working point
#
# Usage:  bash 07_plot_templates.sh
#         KINDISC_MODEL=nn bash 07_plot_templates.sh     (NN templates)

(
  set -euo pipefail
  cd "$(dirname "${BASH_SOURCE[0]}")"

  CAMPAIGN=Summer24; YEAR=2024; LUMI=109634
  TAGGER_KEY="btagUParTAK4B"; TAGGER_SHORT="UParTAK4B"; TAGGER_WPS="L,M,T,XT,XXT"

  # KINDISC_MODEL / KINDISC_TAG select the BDT or NN templates
  source 000_common.sh

  TEMPLATE_FILE="output/fit_results/${CAMPAIGN}_${YEAR}${KINDISC_TAG}/fit_templates_${TAGGER_KEY}.root"
  PLOTDIR="output/plots/kindisc_datamc/${CAMPAIGN}_${YEAR}${KINDISC_TAG}"
  if [[ ! -f "${TEMPLATE_FILE}" ]]; then
    echo "ERROR: ${TEMPLATE_FILE} not found (run 06_make_templates.sh first)" >&2
    exit 1
  fi

  # LCG view: provides uproot, matplotlib and mplhep
  unset PYTHONHOME PYTHONPATH
  set +u
  source /cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/setup.sh
  set -u

  echo ">>> kindisc model: ${KINDISC_MODEL}"
  echo ">>> templates:     ${TEMPLATE_FILE}"
  python3 scripts/templates/plot_templates.py \
    -i "${TEMPLATE_FILE}" \
    -o "${PLOTDIR}" \
    -t "${TAGGER_SHORT}" \
    --wp-names "${TAGGER_WPS}" \
    -l "${LUMI}"

  echo ""
  echo " Next: KINDISC_MODEL=${KINDISC_MODEL} bash 08_run_fit_combine.sh"
)
