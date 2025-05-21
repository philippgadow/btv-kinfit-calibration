#!/bin/bash

CAMPAIGN=Summer22_2022
LUMI=7980
BASEDIR_FIT=/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays_bdt/${Summer22_2022}

rm -r fit_results

python scripts/fit_roofit/Templated_btagEffFitter.py --taggers metadata/taggers_Summer22.json --inDir ${BASEDIR_FIT} --lumi ${LUMI}