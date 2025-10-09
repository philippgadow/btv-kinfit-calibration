# SFb-ttkinFit



## Getting started

Installation

```bash

git clone ssh://git@gitlab.cern.ch:7999/cms-btv/btv-sf-code/sfb-ttkinfit.git
cd sfb-ttkinfit/

# get commissioning framework
git clone git@github.com:cms-btv-pog/BTVNanoCommissioning.git
```

**Note:** until (including) commit `#ce133b8985ab7473ff335dcaa95b8d5cb87125a9` git submodules were used to keep track of the BTVNanoCommissioning framework version. After that commit, simply the current master version is used and one has to rely on the hope that the code in this git project works with the master.

## Running the fits

There are several steps involved in getting the scale factors with the kinematic fit method.
Bash scripts have been prepared to provide convenience methods and simplify the process.
They should be executed one after the other, following the order of the numbers in their names.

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

### 00. Set up the environment

This command sets up the environment:

```bash
source 00_activate_env.sh 
```

The script first initializes a grid proxy for authenticating with grid services, then detects the host environment to load the appropriate software stack. Depending on whether the host is at DESY or CERN, it sources the correct grid UI, sets environment variables, and activates a specific conda environment for the `btv_coffea` analysis framework.
After the environment is ready, the script installs the BTVNanoCommissioning package in editable mode and installs any required Python dependencies listed in requirements.txt.

### 01. Run a small test

This command runs a small test:

```bash
source 01_run_sf_ttbar_kin_localtest.sh
```

It copies a configuration file with few datasets of 2022 data and ttbar MC into the metadata directory, sets up a grid proxy, and defines the workflow to run.
It then calls runner.py with parameters specifying the workflow, configuration, campaign, year, and grid credentials. The run uses four workers, processes up to ten events, enables all systematics, and overwrites previous outputs.

### 02. Get filelists for full workflow

This command fetches the full filelists:

```bash
source 02_fetch_json_sf_ttbar_kin.sh
```

While there are already filelists present in the `metadata/` directory of this project, you may want to update these to make sure that the paths of the datasets are up to date.
In the script, a configuration, grid proxy, and workflow name are defined. It then selects a specific campaign and data-taking year. Several campaign blocks are provided for quick switching between years and dataset definitions by commenting or uncommenting the relevant lines.
After setting the campaign and dataset strings, the script runs `BTVNanoCommissioning/scripts/fetch.py`, which retrieves datasets from DAS using the chosen campaign and workflow.

### 03. Run workflows

This command runs the full workflows to produce histograms and root files with arrays.

```bash
source 03_run_sf_ttbar_kin_runner.sh
```

This script submits BTVNanoCommissioning production jobs for a chosen campaign and year, using a VOMS grid proxy and Dask on HTCondor.
It first selects the target campaign, for example `Summer22`, `Summer22EE`, `Summer23`, `Summer23BPix`, or `Summer24`, then copies the corresponding metadata into the package.
You can control the cluster scale with `NJOBS`, and the script sets memory, disk, chunk size, retries, and file size limits for robust execution.
Within `BTVNanoCommissioning`, it runs four blocks that you can toggle with `RUN_DATA`, `RUN_MC`, `RUN_MINOR_MC`, and `RUN_SYST_MC`. These launch data jobs, the main MC with full systematics, minor MC samples, and alternative systematic MC samples. All runs point to the correct JSONs under `metadata/<CAMPAIGN>`, pass the campaign and year, supply the proxy path, and use array execution with HTCondor scaling.

**Note:** The array output of this task, not the histograms, (currently, as of 07.10.2025 without lepton corrections and perhaps ill-configured pile-up profile) has been replicated at

```bash
/eos/cms/store/group/phys_btag/pgadow/ttbar_kinfit/arrays_sf_ttdilep_kin{data,MC,systMC}_Summer24_2024_sf_ttdilep_ki
```

### 04. Create plot of key distributions from coffea histograms

This command runs a plotting script

```bash
source 04_plot_sf_ttbar_kin.sh
```

This script generates data versus MC comparison plots for the `sf_ttdilep_kin` workflow. It uses the produced `.coffea` files and a given integrated luminosity to create linear and log scale plots, split by sample flavor.


**Note:** you need to update the paths inside the script to point to the correct ones.
Update `INPUT_FILES` with your data and MC files, set `LUMI` to the correct luminosity, and adjust `VARIABLES` if needed. The plots are saved to `output/plots/input_features` (referring to the input features of the BDT trained in the next step). 
You can determine the luminosity with `BTVNanoCommissioning/scripts/dump_processed.py` or, if needed, brilcalc (see inside the script for details).


### 05. Train BDT

#### Using TMVA

This command schedules a training of the BDT with TMVA:

```bash
source 05_train_bdt_tmva.sh
```

The script trains and evaluates a BDT (Boosted Decision Tree) classifier for the scale factor analysis. It defines the campaign and year, then sets the input ROOT file path within the analysis output directory. If the merged ROOT file does not exist, the script creates it by combining individual files with hadd. It then runs a grid of training jobs for different jet categories and event splits, calling the ROOT macro `KIN_trainClassifier.C` for each combination.
The training runs inside an isolated LCG ROOT environment to ensure a clean setup independent of a local python setup. After training, the script reactivates the `btv_coffea` environment and runs `BDT_ResponsePlotter.py` to produce evaluation plots of the trained models. 

The training could take some time, as it loops over odd and even splits and three categories `leading`, `subleading` and `other`. You should estimate that for each training (out of the six), it could take up to 45 min.

**Note:** Stored BDT trainings are provided as part of this git project. You may want to copy them if you don't run the training:

```bash
mkdir -p output/bdt
cp -r metadata/bdt_v00/* output/bdt/*
```


#### Using XGBoost

not yet supported

### 06. Apply BDT scores to inputs

#### Using TMVA

This command injects the scores of a trained BDT to the merged ROOT arrays, which is needed for the scale factor extraction in the following step.

```bash
source 06_apply_bdt_tmva.sh
```

This script augments the merged ROOT arrays with the score of the trained kinematic BDT to data and ttbar MC samples for a chosen campaign and year. It runs inside an LCG ROOT environment sourced from CVMFS, with Python variables unset to avoid conflicts. For each data period, it merges per file ROOT outputs with hadd if needed, runs `KIN_applyClassifier.C` to write BDT scores, then moves the results into a central fit directory under `arrays_bdt/<CAMPAIGN>_<YEAR>`.
It processes the nominal ttbar MC sample, JER and JES shifted samples, and a set of alternative ttbar systematics, for example tune up or down, top mass variations, and hdamp variations. Each sample is merged if missing, passed through the classifier, and the resulting _BDT.root file is collected in the fit directory.

**Note:** The array output of this step (currently, as of 07.10.2025 without lepton corrections and perhaps ill-configured pile-up profile) has been replicated at

```bash
/eos/cms/store/group/phys_btag/pgadow/ttbar_kinfit/Summer24_2024
```

#### Using XGBoost

not yet supported

### 07. Run scale factor fits

This command schedules the scale factor extraction with a template fit based on the BDT score as a discriminant:

```bash
source 07_run_fit.sh
```

This script runs the full kinematic fit and scale factor production chain inside an LCG ROOT environment. It selects a campaign, year, and integrated luminosity, prepares output folders, removes stale compiled artifacts, then calls the templated fitter to build templates and perform the fits.

After the fits, it creates a b-tagging scale factor summary, converts the results from CSV to POG JSON with metadata, and produces quick validation plots for several working points. Outputs are written under `output/fit_results/<CAMPAIGN>_<YEAR>` and `output/scale_factors/UParTAK4B`.
