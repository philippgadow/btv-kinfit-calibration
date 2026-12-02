#!/bin/bash
# Data/MC validation plots from the ttdilep_sf histograms produced by 09_produce_validation.sh:
#   control/     standard data/MC plots, no b-tagging SFs (plotdataMC.py)
#   btagSF/      per WP: tagged-jet pT, |eta|, discriminant with and without per-jet SFs,
#                tag rate (tagged / all jets) vs pT and |eta|, and summary.txt with
#                tagged-jet yields (scripts/plot_btagSF_validation.py)
#
# Outputs: output/plots/validation_<CAMPAIGN>_kinfit/, or validation_<CAMPAIGN>/ for
#          SELECTION=default (override with PLOT_DIR=...)
# Inputs:  BTVNanoCommissioning/hists_ttdilep_sf_*/ (override with COFFEA_DIR=...)
#
# Usage:  bash 10_plot_validation.sh
#         CAMPAIGN=Prompt25 bash 10_plot_validation.sh
#         SELECTION=default bash 10_plot_validation.sh  (outputs of SELECTION=default in 09)
#         WPS="M,T" VARIABLES=all bash 10_plot_validation.sh

CAMPAIGN=${CAMPAIGN:-Summer24}
WORKFLOW=ttdilep_sf

SELECTION=${SELECTION:-kinfit}
case "$SELECTION" in
    default) SEL_SUBDIR="";                   SEL_TAG="" ;;
    kinfit) SEL_SUBDIR="/validation_kinfit"; SEL_TAG="_kinfit" ;;
    *)      echo "ERROR: unknown SELECTION '${SELECTION}' (use kinfit or default)" >&2; exit 1 ;;
esac

# integrated luminosity in /pb, see 04_plot_sf_ttbar_kin.sh for how to compute it
# for the processed data (dump_processed.py + brilcalc)
case "$CAMPAIGN" in
    Summer24) DEFAULT_YEAR=2024; DEFAULT_LUMI=109634 ;;
    Prompt25) DEFAULT_YEAR=2025; DEFAULT_LUMI=110026 ;;
    *)        DEFAULT_YEAR="";   DEFAULT_LUMI="" ;;
esac
YEAR=${YEAR:-$DEFAULT_YEAR}
LUMI=${LUMI:-$DEFAULT_LUMI}
if [[ -z "$LUMI" ]] || [[ -z "$YEAR" ]]; then
    echo "ERROR: no defaults for ${CAMPAIGN}, set YEAR=<year> and LUMI=<value in /pb>" >&2
    exit 1
fi

# working points for the b-tag SF plots, comma separated (empty = all in the histograms)
WPS=${WPS:-}

# control-plot variables, comma separated; "all" plots every histogram
VARIABLES=${VARIABLES:-btagUParTAK4B,jet0_pt,jet1_pt,jet0_eta,jet1_eta,njet}

# include minor (non-ttbar) MC backgrounds produced by 09_produce_validation.sh
INCLUDE_MINOR=${INCLUDE_MINOR:-true}

# directory holding the hists_ttdilep_sf_* outputs of 09 (default: BTVNanoCommissioning/)
# and directory for the plots; absolute paths, or relative to sfb-ttkinfit/
TOPDIR=$(pwd)
COFFEA_DIR=${COFFEA_DIR:-${TOPDIR}/BTVNanoCommissioning${SEL_SUBDIR}}
PLOT_DIR=${PLOT_DIR:-${TOPDIR}/output/plots/validation_${CAMPAIGN}${SEL_TAG}}
[[ "$COFFEA_DIR" = /* ]] || COFFEA_DIR=${TOPDIR}/${COFFEA_DIR}
[[ "$PLOT_DIR" = /* ]] || PLOT_DIR=${TOPDIR}/${PLOT_DIR}

cd BTVNanoCommissioning

hist_file() {
    local name="hists_${WORKFLOW}_$1_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"
    echo "${COFFEA_DIR}/${name}/${name}.coffea"
}

INPUT_FILES="$(hist_file data),$(hist_file MC)"
for f in $(echo "$INPUT_FILES" | tr ',' ' '); do
    if [[ ! -f "$f" ]]; then
        echo "ERROR: missing ${f}, run 09_produce_validation.sh first" >&2
        exit 1
    fi
done
if [[ "$INCLUDE_MINOR" == "true" ]]; then
    if [[ -f "$(hist_file minor_MC)" ]]; then
        INPUT_FILES="${INPUT_FILES},$(hist_file minor_MC)"
        echo ">>> Including minor backgrounds: $(hist_file minor_MC)"
    else
        echo ">>> Minor-MC hists not found ($(hist_file minor_MC)); plotting without minor backgrounds."
    fi
fi

OUTDIR=${PLOT_DIR}
mkdir -p ${OUTDIR}

# control plots without b-tagging SFs
echo ">>> control plots"
python scripts/plotdataMC.py -i $INPUT_FILES --lumi $LUMI -p ${WORKFLOW} -v $VARIABLES --split sample_flav --ext control || exit 1
python scripts/plotdataMC.py -i $INPUT_FILES --lumi $LUMI -p ${WORKFLOW} -v $VARIABLES --split sample_flav --ext control --log || exit 1
rm -rf ${OUTDIR}/control
mv plot/${WORKFLOW}_control ${OUTDIR}/control

# b-tag SF validation on tagged jets
echo ">>> b-tag SF validation plots"
rm -rf ${OUTDIR}/btagSF
python scripts/plot_btagSF_validation.py -i $INPUT_FILES --lumi $LUMI -o ${OUTDIR}/btagSF ${WPS:+--wps $WPS} || exit 1

cd -
echo ">>> plots in ${OUTDIR}/"
