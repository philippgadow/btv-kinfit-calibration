# SFb-ttkinFit

Extraction of b-tagging scale factors using the kinematic fit method in dileptonic tt̄ events.

### Supported campaigns

| Era | Campaign | √s | Available taggers | Jets |
|-----|----------|----|-------------------|------|
| 2016 preVFP | `2016preVFP-UL` | 13 TeV | DeepJet (v9), UParTAK4 (v15) | AK4 Puppi (v15) |
| 2016 postVFP | `2016postVFP-UL` | 13 TeV | DeepJet (v9), UParTAK4 (v15) | AK4 Puppi (v15) |
| 2017 | `2017-UL` | 13 TeV | DeepJet (v9), UParTAK4 (v15) | AK4 Puppi (v15) |
| 2018 | `2018-UL` | 13 TeV | DeepJet (v9), UParTAK4 (v15) | AK4 Puppi (v15) |
| 2022 preEE | `Summer22` | 13.6 TeV | DeepJet (v12), PNet (v12), RobustParTAK4 (v12), UParTAK4 (v15) | AK4 Puppi |
| 2022 postEE | `Summer22EE` | 13.6 TeV | DeepJet (v12), PNet (v12), RobustParTAK4 (v12), UParTAK4 (v15)  | AK4 Puppi |
| 2023 preBPix | `Summer23` | 13.6 TeV | DeepJet (v12), PNet (v12), RobustParTAK4 (v12), UParTAK4 (v15)  | AK4 Puppi |
| 2023 postBPix | `Summer23BPix` | 13.6 TeV | DeepJet (v12), PNet (v12), RobustParTAK4 (v12), UParTAK4 (v15)  | AK4 Puppi |
| 2024 | `Summer24` | 13.6 TeV | UParTAK4 (v15) | AK4 Puppi |
| 2025 | `Prompt25` | 13.6 TeV | UParTAK4 (v15) | AK4 Puppi |

The tagger working points for each campaign are defined in `metadata/taggers_<CAMPAIGN>.json`.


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

Each script contains commented-out campaign blocks for all supported eras. Uncomment the desired campaign before running.

```bash
source 00_activate_env.sh 
source 01_run_sf_ttbar_kin_localtest.sh
source 02_fetch_json_sf_ttbar_kin.sh
source 03_run_sf_ttbar_kin_runner.sh
source 04_plot_sf_ttbar_kin.sh
source 05_train_bdt_tmva.sh       # or: source 05_train_bdt_xgboost.sh
source 06_apply_bdt_tmva.sh       # or: source 06_apply_bdt_xgboost.sh
bash 07_run_fit_roofit.sh         # or: bash 07_run_fit_combine.sh
```

**Run 2 vs Run 3 differences:** The scripts automatically handle era-dependent configuration such as the tagger (DeepJet for Run 2 UL, UParTAK4 for Run 3), the tt̄ sample name (`TTTo2L2Nu` at 13 TeV vs `TTto2L2Nu` at 13.6 TeV), and cross-sections.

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

The `TTBAR_REWEIGHTS` variable (default: `full`) controls which tt̄ reweighting corrections are applied. `full` enables all per-event reweights including the ML-based hdamp reweighting; use `partial` to skip the hdamp ML weights (e.g. when running without the ONNX model).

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
It first selects the target campaign (any of the supported campaigns listed above, including Run 2 UL eras), then copies the corresponding metadata into the package.
You can control the cluster scale with `NJOBS`, and the script sets memory, disk, chunk size, retries, and file size limits for robust execution.
Within `BTVNanoCommissioning`, it runs four blocks that you can toggle with `RUN_DATA`, `RUN_MC`, `RUN_MINOR_MC`, and `RUN_SYST_MC`. These launch data jobs, the main MC with full systematics, minor MC samples, and alternative systematic MC samples. All runs point to the correct JSONs under `metadata/<CAMPAIGN>`, pass the campaign and year, supply the proxy path, and use array execution with HTCondor scaling.

The `RUN_MC` block passes `--ttbar-reweights full`, which enables all per-event tt̄ reweighting corrections on the nominal MC, including the ML-based hdamp weight (`hdampML_weight`) and its up/down variations. The `RUN_SYST_MC` block processes the dedicated alternative MC samples (tune, top mass, hdamp) without reweights (`--isSyst=False`).

**Note:** The Summer24 array output of this task (as of 07.10.2025, without lepton corrections) has been replicated at

```bash
/eos/cms/store/group/phys_btag/pgadow/ttbar_kinfit/arrays_sf_ttdilep_kin_{data,MC,syst_MC}_Summer24_2024_sf_ttdilep_ki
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

Two BDT back-ends are available: **TMVA** and **XGBoost**.

#### TMVA

```bash
source 05_train_bdt_tmva.sh
```

The script trains and evaluates a BDT classifier for the scale factor analysis using TMVA. It defines the campaign and year, then sets the input ROOT file path within the analysis output directory. If the merged ROOT file does not exist, the script creates it by combining individual files with hadd. It then runs a grid of training jobs for different jet categories and event splits, calling the ROOT macro `KIN_trainClassifier.C` for each combination.
The training runs inside an isolated LCG ROOT environment to ensure a clean setup independent of a local python setup. After training, it runs `BDT_ResponsePlotter.py` to produce evaluation plots of the trained models.

The training could take some time, as it loops over odd and even splits and three categories `leading`, `subleading` and `other`. You should estimate that for each training (out of the six), it could take up to 45 min.

#### XGBoost

```bash
source 05_train_bdt_xgboost.sh
```

The XGBoost variant trains the same jet-category × split grid using the Python `xgboost` library instead of TMVA. The trained models are saved as `.json` files under `output/bdt/<CAMPAIGN>_xgboost/`.

The tt̄ sample name is automatically selected based on the campaign (Run 2: `TTTo2L2Nu_TuneCP5_13TeV-powheg-pythia8`, Run 3: `TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8`).

**Note:** Stored BDT trainings are provided as part of this git project. You may want to copy them if you don't run the training:

```bash
mkdir -p output/bdt
cp -r metadata/bdt_v00/* output/bdt/
```

### 06. Apply BDT scores to inputs

This command injects the scores of a trained BDT to the merged ROOT arrays, which is needed for the scale factor extraction in the following step.

```bash
source 06_apply_bdt_tmva.sh       # if trained with TMVA
source 06_apply_bdt_xgboost.sh    # if trained with XGBoost
```

Both scripts augment the merged ROOT arrays with the kinematic BDT score (`kindisc` branch) for data, nominal tt̄ MC, JER/JES shifted samples, and alternative tt̄ systematics (tune up/down, top mass variations, hdamp variations). They run inside an LCG ROOT environment sourced from CVMFS, with Python variables unset to avoid conflicts.

The TMVA variant calls the ROOT macro `KIN_applyClassifier.C`; the XGBoost variant uses a Python script with `xgboost` inference. Both produce output files in `arrays_bdt/<CAMPAIGN>_<YEAR>[_xgboost]/`.

The alternative MC sample names differ between Run 2 and Run 3 and are automatically selected.

**Note:** The Summer24 array output of this step (as of 07.10.2025, without lepton corrections) has been replicated at

```bash
/eos/cms/store/group/phys_btag/pgadow/ttbar_kinfit/Summer24_2024
```

### 07. Run scale factor fits

This command schedules the scale factor extraction with a template fit based on the BDT score as a discriminant:

```bash
bash 07_run_fit_roofit.sh    # RooFit-based fitter (default)
bash 07_run_fit_combine.sh   # Combine-based fitter (alternative)
```

> **Note:** The Combine fitter requires a CMSSW area with `HiggsAnalysis/CombinedLimit` installed. The script auto-sets this up in `cmssw_combine/` on first run (not tracked by git).

This script runs the full kinematic fit and scale factor production chain inside an LCG ROOT environment. It selects a campaign, year, and integrated luminosity, prepares output folders, removes stale compiled artifacts, then calls the templated fitter to build templates and perform the fits.

The tagger configuration is automatically determined from the campaign:
- **Run 2 UL:** DeepJet (`btagDeepFlavB`), correction name `DeepFlav_kinfit`
- **Run 3:** UParTAK4 (`btagUParTAK4B`), correction name `UParTAK4_kinfit`

Two important fitter options are configured at the top of the script:
- **`--hdamp-source weight`** (default): uses the ML-predicted per-event hdamp reweighting factors (`weight_syst_hdampMLUp/Down`) from the nominal MC instead of running separate template jobs for the dedicated hdamp samples. Set to `sample` to fall back to the dedicated Hdamp-158/418 MC samples.
- **`--pdf-mode combined`** (default): uses the combined PDF+αs uncertainty (`PDFaS`) as a single nuisance parameter. Set to `split` to treat PDF and αs variations independently.

#### Template creation: serial vs HTCondor

The template creation step (filling ~5 000 histograms from millions of events) is by far the most time-consuming part. The script provides a toggle at the top:

```bash
USE_HTCONDOR=true   # parallelise via HTCondor (DESY bird), ~20 min
USE_HTCONDOR=false  # serial in-process, ~12 h
```

- **`USE_HTCONDOR=true`** (default): exports `CAMPAIGN`, `YEAR`, `LUMI` and calls `07a_submit_templates_condor.sh`, which splits the work into ~30 HTCondor jobs, waits for completion, and merges the per-job ROOT files with `hadd`. The fit then runs with `--recycleTemplates`.
- **`USE_HTCONDOR=false`**: if a template file already exists it is reused (`--recycleTemplates`); otherwise templates are created serially in the same process.

#### 07a. HTCondor template creation (`07a_submit_templates_condor.sh`)

This helper script is called automatically by `07_run_fit.sh` when `USE_HTCONDOR=true`. It can also be run standalone:

```bash
bash 07a_submit_templates_condor.sh
```

Workflow:
1. Classify BDT ROOT files by key (data, mc, mcjesup, …)
2. Split large keys into ~2 M-event chunks
3. Write per-job JSON configs + HTCondor submit files
4. Submit to HTCondor, wait for all jobs to complete
5. Merge per-job ROOT files with `hadd` → final template file

Each HTCondor job runs `scripts/fit_roofit/template_worker.py`, a standalone worker optimised for single-threaded batch execution. Job configs, logs, and intermediate output are stored under `condor_templates/<CAMPAIGN>_<YEAR>/`.

When called from `07_run_fit.sh`, the campaign settings (`CAMPAIGN`, `YEAR`, `LUMI`) are inherited from the environment. When run standalone, the defaults in the script are used.

#### Post-processing

After the fits, the script:
1. Creates a b-tagging scale factor summary (`createSFbSummaryReport.py`)
2. Converts the results from CSV to POG JSON with metadata, including working point definitions from `metadata/taggers_<CAMPAIGN>.json` (`csv2jsonpog.py`)
3. Produces quick validation plots for several working points (L, M, T, XT, XXT)

Outputs are written under `output/fit_results/<CAMPAIGN>_<YEAR>` and `output/scale_factors/<CAMPAIGN>_<YEAR>/<TAGGER>`.
