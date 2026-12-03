#!/bin/bash
# Step 03: data/MC plots of the input variables, from the coffea histograms
# that steps 01/02 write into BTVNanoCommissioning/.
#   bash 03_plot_sf_ttbar_kin.sh          full Summer24 production (step 02)
#   TEST=1 bash 03_plot_sf_ttbar_kin.sh   local test (step 01)
#
# Luminosity of the processed data (if it crashes, see README, step 03):
#   python BTVNanoCommissioning/scripts/dump_processed.py -t all -n sfb -y 2024 \
#     -c BTVNanoCommissioning/hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_kin/hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_kin.coffea \
#     -j metadata/Summer24/data_Summer24_2024_sf_ttdilep_kin.json
if [[ "${TEST:-0}" == "1" ]]; then
    CAMPAIGN="test_Summer24"
    INPUT_FILES="hists_sf_ttdilep_kin_test_sfbttkinfit_Summer24/hists_sf_ttdilep_kin_test_sfbttkinfit_Summer24.coffea"
    LUMI=94.7
else
    CAMPAIGN="Summer24"
    INPUT_FILES="hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_kin/hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_kin.coffea,hists_sf_ttdilep_kin_MC_Summer24_2024_sf_ttdilep_kin/hists_sf_ttdilep_kin_MC_Summer24_2024_sf_ttdilep_kin.coffea"
    LUMI=109634
fi

# Variables to plot: "all" or a comma-separated list
VARIABLES=all

echo ">>> plotting ${CAMPAIGN} into output/plots/input_features_${CAMPAIGN}"

# Add the minor backgrounds (needs step 02 with RUN_MINOR_MC=1)
INCLUDE_MINOR=${INCLUDE_MINOR:-false}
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
