#!/usr/bin/env bash

# Everything that needs LCG, ROOT, and the CVMFS Python runs in a subshell
(
  # prevent inherited Python vars from confusing the LCG Python
  unset PYTHONHOME PYTHONPATH

  echo "Activating LCG_104, x86_64 el9 gcc13 opt ..."
  source /cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/setup.sh

  PY=/cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/bin/python3



  # Choose campaign, year, and lumi
  CAMPAIGN=Summer22; YEAR=2022; LUMI=530;  # Test lumi
  # CAMPAIGN=Summer22; YEAR=2022; LUMI=7980;  # Full 2022 preEE
  # CAMPAIGN=Summer22EE; YEAR=2022; LUMI=26670;
  # CAMPAIGN=Summer23; YEAR=2023; LUMI=17794;
  # CAMPAIGN=Summer23BPix; YEAR=2023; LUMI=9451;
  # CAMPAIGN=Summer24; YEAR=2024; LUMI=106188;
  # CAMPAIGN=Winter25; YEAR=2025; LUMI=52989;
  # --- Run 2 UL ---
  # CAMPAIGN=2016preVFP-UL; YEAR=2016; LUMI=19520;
  # CAMPAIGN=2016postVFP-UL; YEAR=2016; LUMI=16810;
  # CAMPAIGN=2017-UL; YEAR=2017; LUMI=41480;
  # CAMPAIGN=2018-UL; YEAR=2018; LUMI=59830;

  # Tagger config: Run 2 uses DeepJet (btagDeepFlavB), Run 3 uses UParTAK4
  if [[ "$CAMPAIGN" == *"-UL" ]]; then
    TAGGER_KEY="btagDeepFlavB"
    TAGGER_SHORT="DeepFlavB"
    CORR_NAME="DeepFlav_kinfit"
  else
    TAGGER_KEY="btagUParTAK4B"
    TAGGER_SHORT="UParTAK4B"
    CORR_NAME="UParTAK4_kinfit"
  fi

  # TODO: change path in 000_common.sh
  # This will define BASEDIR_ARRAYS_BDT
  source 000_common.sh

  # Testing: use test BDT output
  BASEDIR_FIT="${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}_test"

  OUTPUTDIR="output/fit_results/${CAMPAIGN}_${YEAR}"
  mkdir -p "$BASEDIR_FIT" "$OUTPUTDIR"

  # Clean up scripts
  rm -f scripts/fit_roofit/"*.pcm" scripts/fit_roofit/"*.so" scripts/fit_roofit/"*.d"

  # Run fits
  # ------------
  # TODO: update paths in my_config.yaml
  # Count event yields
  "$PY" scripts/fit_roofit/getTotalEventWeigths.py \
    "${OUTPUTDIR}/eventyields_${CAMPAIGN}_${YEAR}.yaml" \
    --config my_config.yaml

  # Run template creation and fits
  "$PY" scripts/fit_roofit/Templated_btagEffFitter.py \
    --threads 2 \
    --taggers "metadata/taggers_${CAMPAIGN}.json" \
    --inDir "$BASEDIR_FIT" \
    --outDir "$OUTPUTDIR" \
    --lumi "$LUMI" \
    --evtyield_yaml "${OUTPUTDIR}/eventyields_${CAMPAIGN}_${YEAR}.yaml"

    # add --recycleTemplates if you want to reuse existing templates
    # add --max_events 10000 to run over a subset of events for development or tutorial

  # Create SF summary, enable or disable lines per year as needed
  # "$PY" scripts/fit_roofit/createSFbSummaryReport.py -i "kin":output/fit_results/${CAMPAIGN}_${YEAR}/kindisc_btagRobustParTAK4B_fits.pck -o output/scale_factors/${CAMPAIGN}_${YEAR}/RobustParTAK4B --lumi "$LUMI"
  # "$PY" scripts/fit_roofit/createSFbSummaryReport.py -i "kin":output/fit_results/${CAMPAIGN}_${YEAR}/kindisc_btagPNetB_fits.pck -o output/scale_factors/${CAMPAIGN}_${YEAR}/PNet --lumi "$LUMI"
  "$PY" scripts/fit_roofit/createSFbSummaryReport.py \
    -i "kin":output/fit_results/${CAMPAIGN}_${YEAR}/kindisc_${TAGGER_KEY}_fits.pck \
    -o output/scale_factors/${CAMPAIGN}_${YEAR}/${TAGGER_SHORT} \
    --lumi "$LUMI"

  # Convert CSV to POG JSON
  "$PY" scripts/fit_roofit/csv2jsonpog.py \
    output/scale_factors/${CAMPAIGN}_${YEAR}/${TAGGER_SHORT}/kin_calib.csv \
    output/scale_factors/${CAMPAIGN}_${YEAR}/${TAGGER_SHORT}/${CORR_NAME}_v0.json \
    --tagger "${TAGGER_SHORT%%B}" \
    --era "${YEAR}_${CAMPAIGN}" \
    --corr-name "${CORR_NAME}" \
    --version 1 \
    --eta-flow error \
    --pt-flow clamp \
    --meta-file "metadata/taggers_${CAMPAIGN}.json" \
    --meta-key "${TAGGER_KEY}" \
    --fill-20-30-from-30 \
    --unc-factor 2.0 \
    --nominal-syst central


  # Plot SFs for several working points
  for wp in L M T XT XXT; do
    "$PY" scripts/fit_roofit/plot_sf_from_json.py \
      output/scale_factors/${CAMPAIGN}_${YEAR}/${TAGGER_SHORT}/${CORR_NAME}_v0.json \
      --out "output/scale_factors/${CAMPAIGN}_${YEAR}/${TAGGER_SHORT}/plot_sf_${wp}.png" \
      --corr-name-contains "kinfit" \
      --wp "$wp" \
      --flavor "5" \
      --eta "1.2" \
      --exclude "statistic"
  done
)

