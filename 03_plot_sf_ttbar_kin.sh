#!/bin/bash


### ------------------------------------------------
# note: you can find out how much luminosity your processed data corresponds to with the following command:
# ```
# python BTVNanoCommissioning/scripts/dump_processed.py -t all -c BTVNanoCommissioning/hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_kin/hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_kin.coffea -n sfb -j metadata/Summer24/data_Summer24_2024_sf_ttdilep_kin.json -y 2024
# ```
# 
# In case that this crashes, you need to manually set up brilcal
# ```
# source /cvmfs/cms-bril.cern.ch/cms-lumi-pog/brilws-docker/brilws-env
# brilcalc lumi --normtag /cvmfs/cms-bril.cern.ch/cms-lumi-pog/Normtags/normtag_BRIL.json -c web -i sfb_lumi.json
# ```
### ------------------------------------------------

# Input coffea histograms written by step 02 (in BTVNanoCommissioning/).
#   default:  full Summer24 production (step 02)
#   TEST=1:   output of the local test (step 01)
if [[ "${TEST:-0}" == "1" ]]; then
    CAMPAIGN="test_Summer24"
    INPUT_FILES="hists_sf_ttdilep_kin_test_sfbttkinfit_Summer24/hists_sf_ttdilep_kin_test_sfbttkinfit_Summer24.coffea"
    LUMI=94.7
else
    CAMPAIGN="Summer24"
    INPUT_FILES="hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_kin/hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_kin.coffea,hists_sf_ttdilep_kin_MC_Summer24_2024_sf_ttdilep_kin/hists_sf_ttdilep_kin_MC_Summer24_2024_sf_ttdilep_kin.coffea"
    LUMI=109634
fi

# TODO: currently all varaibles are plotted, you might want to change this
VARIABLES=all

echo ">>> plotting ${CAMPAIGN} into output/plots/input_features_${CAMPAIGN}"

# ---------------------------------------------------------------------------
# Optionally include minor (non-ttbar) MC backgrounds (single top, diboson,
# semileptonic ttbar) in the data/MC comparison. Their histograms come from
# step 02 (RUN_MINOR_MC). The minor-MC coffea path is derived automatically
# from the signal-MC entry in INPUT_FILES. Set to false to plot ttbar only.
# plotdataMC.py normalises each sample to lumi via its cross section.
# ---------------------------------------------------------------------------
INCLUDE_MINOR=false
# INCLUDE_MINOR=true
if [[ "$INCLUDE_MINOR" == "true" ]]; then
    MC_ENTRY=$(echo "$INPUT_FILES" | tr ',' '\n' | grep "_MC_" | head -1)
    if [[ -n "$MC_ENTRY" ]]; then
        MINOR_ENTRY="${MC_ENTRY//_MC_/_minor_MC_}"
        if [[ -f "BTVNanoCommissioning/${MINOR_ENTRY}" ]]; then
            INPUT_FILES="${INPUT_FILES},${MINOR_ENTRY}"
            echo ">>> Including minor backgrounds in plots: ${MINOR_ENTRY}"
        else
            echo ">>> Minor-MC hists not found (${MINOR_ENTRY}); plotting without minor backgrounds."
        fi
    fi
fi

mkdir -p output/plots/input_features_${CAMPAIGN}

cd BTVNanoCommissioning
python scripts/plotdataMC.py -i $INPUT_FILES  --lumi $LUMI -p sf_ttdilep_kin -v $VARIABLES --split sample_flav
python scripts/plotdataMC.py -i $INPUT_FILES  --lumi $LUMI -p sf_ttdilep_kin -v $VARIABLES --split sample_flav --log

mv plot ../output/plots/input_features_${CAMPAIGN}
cd -
