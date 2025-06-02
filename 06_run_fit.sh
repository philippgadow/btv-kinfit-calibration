#!/bin/bash

CAMPAIGN=Summer22_2022
LUMI=7980
BASEDIR_FIT=/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays_bdt/${CAMPAIGN}
OUTPUTDIR=output/fit_results/${CAMPAIGN}

rm -r $OUTPUTDIR
python scripts/fit_roofit/Templated_btagEffFitter.py --taggers metadata/taggers_Summer22.json --inDir ${BASEDIR_FIT} --outDir ${OUTPUTDIR} --lumi ${LUMI} --recycleTemplates 
python scripts/fit_roofit/createSFbSummaryReport.py -i "kin":output/fit_results/kindisc_btagDeepFlavB_fits.pck -o output/scale_factors/ --lumi $LUMI
