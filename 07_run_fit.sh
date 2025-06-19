#!/bin/bash

# Ensure a clean root environment
conda deactivate

# on lxplus activate a LCG environment to get a suitable ROOT version
source /cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/setup.sh

CAMPAIGN=Summer22_2022
LUMI=7980
# BASEDIR_FIT=/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays_bdt/${CAMPAIGN}
BASEDIR_FIT=/eos/user/g/gkole/btv/phys_btag/sfb-ttkinfit/arrays_bdt/${CAMPAIGN}
OUTPUTDIR=output/fit_results/${CAMPAIGN}

rm -r $OUTPUTDIR
python scripts/fit_roofit/getTotalEventWeigths.py ${OUTPUTDIR}/event_weights.yaml --config my_config.yaml
python scripts/fit_roofit/Templated_btagEffFitter.py --taggers metadata/taggers_Summer22.json --inDir ${BASEDIR_FIT} --outDir ${OUTPUTDIR} --lumi ${LUMI} --recycleTemplates
python scripts/fit_roofit/createSFbSummaryReport.py -i "kin":output/fit_results/${CAMPAIGN}/kindisc_btagPNetB_fits.pck -o output/scale_factors/PNet --lumi $LUMI
python scripts/fit_roofit/createSFbSummaryReport.py -i "kin":output/fit_results/${CAMPAIGN}/kindisc_btagRobustParTAK4B_fits.pck -o output/scale_factors/RobustParTAK4B --lumi $LUMI
