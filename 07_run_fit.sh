#!/bin/bash

# Ensure a clean root environment
conda deactivate

# on lxplus activate a LCG environment to get a suitable ROOT version
if [[ $(hostname) == *"lxplus"* ]]; then
    echo "Running on lxplus, activating LCG environment..."
    source /cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/setup.sh
else
    echo "Not on lxplus, assuming conda environment is already activated."
    source /cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/setup.sh
fi
# CAMPAIGN=Summer22
# YEAR=2022
# LUMI=7980

CAMPAIGN=Summer24
YEAR=2024
LUMI=100405

# BASEDIR_FIT=/eos/user/g/gkole/btv/phys_btag/sfb-ttkinfit/11Jul2025/arrays_bdt/${CAMPAIGN}_${YEAR}

BASEDIR_FIT=/eos/user/g/gkole/btv/phys_btag/sfb-ttkinfit/arrays_bdt/${CAMPAIGN}_${YEAR}

OUTPUTDIR=output/fit_results/${CAMPAIGN}_${YEAR}

# clean up
rm -r $OUTPUTDIR
rm scripts/fit_roofit/*.pcm scripts/fit_roofit/*.so scripts/fit_roofit/*.d

# run fits
python3 scripts/fit_roofit/getTotalEventWeigths.py ${OUTPUTDIR}/eventyields_${CAMPAIGN}_${YEAR}.yaml --config my_config.yaml
python3 scripts/fit_roofit/Templated_btagEffFitter.py --taggers metadata/taggers_${CAMPAIGN}.json --inDir ${BASEDIR_FIT} --outDir ${OUTPUTDIR} --lumi ${LUMI} --evtyield_yaml ${OUTPUTDIR}/eventyields_${CAMPAIGN}_${YEAR}.yaml --recycleTemplates

# process fit results (based on year, you might have to adjust by commenting out/in the taggers)
# python scripts/fit_roofit/createSFbSummaryReport.py -i "kin":output/fit_results/${CAMPAIGN}_${YEAR}/kindisc_btagRobustParTAK4B_fits.pck -o output/scale_factors/RobustParTAK4B --lumi $LUMI
# python3 scripts/fit_roofit/createSFbSummaryReport.py -i "kin":output/fit_results/${CAMPAIGN}_${YEAR}/kindisc_btagPNetB_fits.pck -o output/scale_factors/PNet --lumi $LUMI
# python scripts/fit_roofit/createSFbSummaryReport.py -i "kin":output/fit_results/${CAMPAIGN}_${YEAR}/kindisc_btagRobustParTAK4B_fits.pck -o output/scale_factors/RobustParTAK4B --lumi $LUMI
python3 scripts/fit_roofit/createSFbSummaryReport.py -i "kin":output/fit_results/${CAMPAIGN}_${YEAR}/kindisc_btagUParTAK4B_fits.pck -o output/scale_factors/UParTAK4B --lumi $LUMI

# convert the created csv file to json format
# python3 scripts/fit_roofit/convert_csv_json.py -i output/scale_factors/UParTAK4B/kin_calib.csv --o output/scale_factors/UParTAK4B/

python scripts/fit_roofit/csv2jsonpog.py output/scale_factors/UParTAK4B/kin_calib.csv output/scale_factors/UParTAK4B/UParTAK4_kinfit_v0.json \
  --tagger UParTAK4 \
  --era 2024_Summer24 \
  --corr-name UParTAK4_kinfit \
  --version 1 \
  --eta-flow error \
  --pt-flow clamp \
  --meta-file metadata/taggers_Summer24.json \
  --meta-key btagUParTAK4B \
  --fill-20-30-from-30 --unc-factor 2.0 --nominal-syst central

for wp in L M T XT XXT; do
  python scripts/fit_roofit/plot_sf_from_json.py \
    output/scale_factors/UParTAK4B/UParTAK4_kinfit_v0.json \
    --out output/scale_factors/UParTAK4B/plot_sf_${wp}.png \
    --corr-name-contains "kinfit" \
    --wp "$wp" \
    --flavor "5" \
    --eta "1.2" \
    --exclude "statistic"
done

#convert the created csv file to json format
python3 scripts/fit_roofit/convert_csv_json.py -i output/scale_factors/PNet/kin_calib.csv --o output/scale_factors/PNet/
python3 scripts/fit_roofit/convert_csv_json.py -i output/scale_factors/UParTAK4B/kin_calib.csv --o output/scale_factors/UParTAK4B/

# activate environment after done
conda activate btv_coffea
