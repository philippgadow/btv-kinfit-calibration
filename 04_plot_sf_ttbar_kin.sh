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

# TODO: you might have to modify this to point to the files you have produced

# 2022
# CAMPAIGN="Summer22"
# INPUT_FILES="hists_sf_ttdilep_kin_data_Summer22_2022_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_Summer22_2022_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_Summer22_2022_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_Summer22_2022_sf_ttdilep_ki.coffea"
# LUMI=7980

# 2022EE
# CAMPAIGN="Summer22EE"
# INPUT_FILES="hists_sf_ttdilep_kin_data_Summer22EE_2022_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_Summer22EE_2022_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_Summer22EE_2022_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_Summer22EE_2022_sf_ttdilep_ki.coffea"
# LUMI=26670

# 2023
# CAMPAIGN="Summer23"
# INPUT_FILES="hists_sf_ttdilep_kin_data_Summer23_2023_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_Summer23_2023_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_Summer23_2023_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_Summer23_2023_sf_ttdilep_ki.coffea"
# LUMI=17794

# 2023BPix
# CAMPAIGN="Summer23BPix"
# INPUT_FILES="hists_sf_ttdilep_kin_data_Summer23BPix_2023_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_Summer23BPix_2023_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_Summer23BPix_2023_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_Summer23BPix_2023_sf_ttdilep_ki.coffea"
# LUMI=9451

# 2024
CAMPAIGN="Summer24"
INPUT_FILES="hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_kin/hists_sf_ttdilep_kin_data_Summer24_2024_sf_ttdilep_kin.coffea,hists_sf_ttdilep_kin_MC_Summer24_2024_sf_ttdilep_kin/hists_sf_ttdilep_kin_MC_Summer24_2024_sf_ttdilep_kin.coffea"
LUMI=109634

# 2025
# CAMPAIGN="Prompt25"
# INPUT_FILES="hists_sf_ttdilep_kin_data_Prompt25_2025_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_Prompt25_2025_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_Prompt25_2025_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_Prompt25_2025_sf_ttdilep_ki.coffea"
# LUMI=110026

# --- Run 2 UL ---
# 2016preVFP
# CAMPAIGN="2016preVFP-UL"
# INPUT_FILES="hists_sf_ttdilep_kin_data_2016preVFP-UL_2016_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_2016preVFP-UL_2016_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_2016preVFP-UL_2016_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_2016preVFP-UL_2016_sf_ttdilep_ki.coffea"
# LUMI=19520

# 2016postVFP
# CAMPAIGN="2016postVFP-UL"
# INPUT_FILES="hists_sf_ttdilep_kin_data_2016postVFP-UL_2016_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_2016postVFP-UL_2016_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_2016postVFP-UL_2016_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_2016postVFP-UL_2016_sf_ttdilep_ki.coffea"
# LUMI=16810

# 2017
# CAMPAIGN="2017-UL"
# INPUT_FILES="hists_sf_ttdilep_kin_data_2017-UL_2017_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_2017-UL_2017_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_2017-UL_2017_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_2017-UL_2017_sf_ttdilep_ki.coffea"
# LUMI=41480

# 2018
# CAMPAIGN="2018-UL"
# INPUT_FILES="hists_sf_ttdilep_kin_data_2018-UL_2018_sf_ttdilep_ki/hists_sf_ttdilep_kin_data_2018-UL_2018_sf_ttdilep_ki.coffea,hists_sf_ttdilep_kin_MC_2018-UL_2018_sf_ttdilep_ki/hists_sf_ttdilep_kin_MC_2018-UL_2018_sf_ttdilep_ki.coffea"
# LUMI=59830


# Testing Summer24
CAMPAIGN="test_Summer24"
INPUT_FILES="hists_sf_ttdilep_kin_test_sfbttkinfit_Summer24/hists_sf_ttdilep_kin_test_sfbttkinfit_Summer24.coffea"
LUMI=94.7

# Testing Run 2 UL
# CAMPAIGN="test_run2"
# INPUT_FILES="hists_sf_ttdilep_kin_test_sfbttkinfit_run2/hists_sf_ttdilep_kin_test_sfbttkinfit_run2.coffea"
# LUMI=157


# TODO: currently all varaibles are plotted, you might want to change this
VARIABLES=all

# ---------------------------------------------------------------------------
# Low-pT variant. Step 03 run with LOWPT=true lowers the jet threshold from 30
# to 15 GeV and writes its coffea histograms into a separate tree; without this
# switch the plots silently show the NOMINAL selection, which covers none of the
# 15-30 GeV region the low-pT measurement is about.
#
# The histogram file NAMES are identical in both cases (they are derived from
# the sample JSON, not from the selection), so the two runs are distinguished by
# the directory they live in -- see COFFEA_DIR below.
# ---------------------------------------------------------------------------
LOWPT=${LOWPT:-false}
if [[ "${LOWPT}" == "true" ]]; then
    LOWPT_TAG="_lowpt"
else
    LOWPT_TAG=""
fi
# Directory holding the coffea histograms to plot. Defaults to the working
# directory of BTVNanoCommissioning, where step 03 leaves them.
COFFEA_DIR=${COFFEA_DIR:-.}
echo ">>> LOWPT=${LOWPT}  ->  plotting from '${COFFEA_DIR}' into input_features_${CAMPAIGN}${LOWPT_TAG}"

# ---------------------------------------------------------------------------
# Optionally include minor (non-ttbar) MC backgrounds (single top, diboson,
# semileptonic ttbar) in the data/MC comparison. Their histograms come from
# step 03 (RUN_MINOR_MC). The minor-MC coffea path is derived automatically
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

mkdir -p output/plots/input_features_${CAMPAIGN}${LOWPT_TAG}

cd BTVNanoCommissioning
python scripts/plotdataMC.py -i $INPUT_FILES  --lumi $LUMI -p sf_ttdilep_kin -v $VARIABLES --split sample_flav
python scripts/plotdataMC.py -i $INPUT_FILES  --lumi $LUMI -p sf_ttdilep_kin -v $VARIABLES --split sample_flav --log

mv plot ../output/plots/input_features_${CAMPAIGN}${LOWPT_TAG}
cd -
