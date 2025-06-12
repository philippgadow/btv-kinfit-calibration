# SFb-ttkinFit



## Getting started

Installation

```bash

git clone --recursive ssh://git@gitlab.cern.ch:7999/cms-btv/btv-sf-code/sfb-ttkinfit.git
cd sfb-ttkinfit/
```

## Running the fits

```bash
source 00_activate_env.sh 
source 01_run_sf_ttbar_kin_localtest.sh
source 02_fetch_json_sf_ttbar_kin.sh
source 03_run_sf_ttbar_kin_runner.sh
source 04_plot_sf_ttbar_kin.sh
#   05_train_bdt_xgboost.sh
source 05_train_bdt_tmva.sh
source 06_apply_bdt_tmva.sh
source 07_run_fit.sh
```
