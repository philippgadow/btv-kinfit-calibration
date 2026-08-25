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

In addition to the standard b-tagging SFs, the pipeline supports deriving **b-jet efficiency scale factors for charm-tagger working points** (see [Charm-tagger b-efficiency](#charm-tagger-b-efficiency-mistag-rates) below). This measurement uses the same kinematic BDT discriminant but defines pass/fail with a 2D cut on the charm-tagger nodes CvL and CvB. It is currently available for `Summer24` and `Prompt25`, with working points defined in `metadata/charm_taggers_<CAMPAIGN>.json`.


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

Each script contains commented-out campaign blocks for all supported eras. Uncomment the desired campaign before running. The only exception is the step-01 local test, which takes the campaign as a command-line argument instead (see below).

```bash
source 00_activate_env.sh 
./01_run_sf_ttbar_kin_localtest.sh Summer24   # quick test; pass a campaign (default Prompt25)
source 02_fetch_json_sf_ttbar_kin.sh
source 03_run_sf_ttbar_kin_runner.sh
source 04_plot_sf_ttbar_kin.sh
source 05_train_bdt_xgboost.sh    # or: source 05_train_bdt_tmva.sh
source 06_apply_bdt_xgboost.sh    # or: source 06_apply_bdt_tmva.sh
bash 07_make_templates.sh         # create the fit templates (once)
bash 08_run_fit_roofit.sh         # then fit them with ONE of the two backends
# optional if you want to run also the alternative combine fit
bash 08_run_fit_combine.sh
```

**Steps 07 and 08.** Template creation (step 07) is separate from the fit (step 08).
Step 07 writes a single, fit-method-independent file

```
output/fit_results/<CAMPAIGN>_<YEAR>/fit_templates_<TAGGER_KEY>.root
```

which **both** step-08 backends read. Run step 07 once, then fit with the RooFit
backend, the Combine backend, or both — they are independent and never overwrite
each other's outputs. The systematics options (`JES_SCHEME`, `PDF_MODE`,
`INCLUDE_MINOR`) are set in step 07 because they decide which histograms are
written; the step-08 scripts must be configured to match.

**Run 2 vs Run 3 differences:** The scripts automatically handle era-dependent configuration such as the tagger (DeepJet for Run 2 UL, UParTAK4 for Run 3), the tt̄ sample name (`TTTo2L2Nu` at 13 TeV vs `TTto2L2Nu` at 13.6 TeV), and cross-sections.

### 00. Set up the environment

This command sets up the environment:

```bash
source 00_activate_env.sh 
```

The script first initializes a grid proxy for authenticating with grid services, then detects the host environment to load the appropriate software stack. Depending on whether the host is at DESY or CERN, it sources the correct grid UI, sets environment variables, and activates a specific conda environment for the `btv_coffea` analysis framework.
After the environment is ready, the script installs the BTVNanoCommissioning package in editable mode and installs any required Python dependencies listed in requirements.txt.

Note: This will likely require more disk space than available on lxplus afs home area. Please consider using either your work area or running on EOS.
If you observe errors, this might point to an incomplete setup of the `btv_coffea` environment.

### 01. Run a small test

This command runs a small local test of the `sf_ttdilep_kin` workflow:

```bash
./01_run_sf_ttbar_kin_localtest.sh [CAMPAIGN]
```

The campaign is passed as an argument (default: `Prompt25`). It can be any supported campaign
(`2016preVFP-UL`, `2016postVFP-UL`, `2017-UL`, `2018-UL`, `Summer22`, `Summer22EE`, `Summer23`,
`Summer23BPix`, `Summer24`, `Prompt25`) or one of the shortcuts `run2` (all UL eras), `run3`
(all Run-3 eras), or `all` (everything). For each campaign the script looks up the matching
test filelist under `metadata/test_sfbttkinfit_<CAMPAIGN>.json` (each containing a couple of
data and ttbar-MC files) and the corresponding data-taking year.

It then calls `runner.py` with the workflow, filelist, campaign, year, and grid proxy. The run
uses the local `futures` executor with four workers, processes up to ten chunks (`--max 10`),
enables all systematics (`--isSyst=all`), writes arrays (`--isArray`), and overwrites previous
outputs. `--skipbadfiles` is set so a transient XRootD read failure skips that file instead of
aborting the whole campaign (the local executor does not retry in this coffea version).

The `TTBAR_REWEIGHTS` variable (default: `full`) controls which tt̄ reweighting corrections are applied. `full` enables all per-event reweights including the ML-based hdamp reweighting; use `partial` to skip the hdamp ML weights (e.g. when running without the ONNX model).

### 02. Get filelists for full workflow

This command fetches the full filelists:

```bash
source 02_fetch_json_sf_ttbar_kin.sh
```

While there are already filelists present in the `metadata/` directory of this project, you may want to update these to make sure that the paths of the datasets are up to date.
Please note, that there is a `metadata/` directory in this project which contains the filelists used to derive the scale factors and another one in `BTVNanoCommissioning/metadata`. If you inspect the bash scripts a bit, you will see that the `02_fetch_json_sf_ttbar_kin.sh` script just updates the filelists in `BTVNanoCommissioning/metadata`. You will have to manually copy them to `metadata/` if you want to update these, as the `03_run_sf_ttbar_kin_runner.sh` script will always copy first the content of `metadata/` into `BTVNanoCommissioning/metadata` before doing anything.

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

The default configuration is that only data, main MC (consists only of the ttbar sample) and systematic variations of the main sample are processed. The minor MC are ignored and only included for checks, as they do not contribute significantly to the MC.

The `RUN_MC` block passes `--ttbar-reweights full`, which enables all per-event tt̄ reweighting corrections on the nominal MC, including the ML-based hdamp weight (`hdampML_weight`) and its up/down variations. The `RUN_SYST_MC` block processes the dedicated alternative MC samples (tune, top mass, hdamp) without reweights (`--isSyst=False`).

**Note:** The Summer24 array output of this task (as of 07.10.2025, without lepton corrections) has been replicated at

```bash
/eos/cms/store/group/phys_btag/pgadow/ttbar_kinfit/arrays_sf_ttdilep_kin_{data,MC,syst_MC}_Summer24_2024_sf_ttdilep_ki
```

#### Where the arrays are written

The `sf_ttdilep_kin` workflow writes the per-event arrays **directly** to the shared
area — there is no separate copy step. The destination is resolved per worker in
`BTVNanoCommissioning/src/BTVNanoCommissioning/workflows/sf_ttdilep_kin.py`, which
appends `btv/phys_btag/sfb-ttkinfit/arrays` to whichever base it finds:

| Environment variable | Effect |
|---|---|
| `SFB_ARRAY_BASE` | Pin the base path explicitly. Takes precedence over autodetection and is created if missing. |
| `SFB_REQUIRE_SHARED_OUTPUT=1` | Fail the job if no shared area is found, instead of silently falling back to the worker's current directory. |

Without either variable the workflow autodetects `/eos/user/<u>/<user>`, then
`/data/dust/user/<user>`, and otherwise falls back to the current directory with a
warning. That fallback is the reason stray `BTVNanoCommissioning/arrays_*`
directories can appear: a batch worker without the dust/EOS mount (or with `$USER`
unset) writes its arrays into the submission directory while the job still reports
success. On HTCondor/dask it is therefore recommended to run with

```bash
export SFB_ARRAY_BASE=/data/dust/user/$USER
export SFB_REQUIRE_SHARED_OUTPUT=1
```

If you do find leftover `BTVNanoCommissioning/arrays_*` directories, they are real
output that never reached the shared area — sync them across (`rsync -a
--ignore-existing`) rather than deleting them. Note that a chunk in which no event
passed the selection is written with only a `TotalEventCount` tree and no `Events`
tree; such files are still needed for the correct event bookkeeping.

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

### 06. Apply BDT scores to inputs

This command injects the scores of a trained BDT to the merged ROOT arrays, which is needed for the scale factor extraction in the following step.

```bash
source 06_apply_bdt_tmva.sh       # if trained with TMVA
source 06_apply_bdt_xgboost.sh    # if trained with XGBoost
```

Both scripts augment the merged ROOT arrays with the kinematic BDT score (`kindisc` branch) for data, nominal tt̄ MC, JER/JES shifted samples, and alternative tt̄ systematics (tune up/down, top mass variations, hdamp variations). They run inside an LCG ROOT environment sourced from CVMFS, with Python variables unset to avoid conflicts.

The TMVA variant calls the ROOT macro `KIN_applyClassifier.C`; the XGBoost variant uses a Python script with `xgboost` inference. Both produce output files in `arrays_bdt/<CAMPAIGN>_<YEAR>[_xgboost]/`.

The alternative MC sample names differ between Run 2 and Run 3 and are automatically selected.

**Minor (non-tt̄) backgrounds:** when the minor-MC arrays
(`arrays_sf_ttdilep_kin_minor_MC_<CAMPAIGN>_<YEAR>_...`) are present, both BDT-apply
scripts — and the HTCondor variant `06a_submit_bdt_condor.sh` — automatically process
every minor sample found under `nominal/<SAMPLE>/` (single top, WW/WZ/ZZ, semileptonic
tt̄, …) and write `<SAMPLE>_BDT.root` into the fit-input directory. These are used as
fixed background templates in step 07 when `INCLUDE_MINOR` is enabled.

**Note:** The Summer24 array output of this step (as of 07.10.2025, without lepton corrections) has been replicated at

```bash
/eos/cms/store/group/phys_btag/pgadow/ttbar_kinfit/Summer24_2024
```

### 07. Create the fit templates

```bash
bash 07_make_templates.sh
```

This step builds the templates for the kinematic fit inside an LCG ROOT
environment. It selects a campaign, year and integrated luminosity, prepares the
output folders, removes stale compiled artifacts, counts the event yields,
optionally computes the minor-background normalisation, and then fills the
pass/fail histograms (serially or via HTCondor). It writes exactly one file:

```
output/fit_results/<CAMPAIGN>_<YEAR>/fit_templates_<TAGGER_KEY>.root
```

**No fit is run here.** The templates are fit-method-independent — both step-08
backends read this same file, so it only has to be produced once per campaign
and configuration.

### 08. Run the scale factor fit

Choose either backend (or run both — they write to separate output trees):

```bash
bash 08_run_fit_roofit.sh    # RooFit-based fitter (default)
bash 08_run_fit_combine.sh   # Combine-based fitter (alternative)
```

Each backend fits the step-07 templates and produces the SF summary, the POG
JSON and the plots.

> **Note:** The Combine fitter requires a CMSSW area with `HiggsAnalysis/CombinedLimit` installed. The script auto-sets this up in `cmssw_combine/` on first run (not tracked by git).

> **Keep the options consistent.** `JES_SCHEME`, `PDF_MODE` and `INCLUDE_MINOR`
> are chosen in step 07 and determine which histograms exist in the template
> file. The step-08 scripts must be set to the same values, otherwise
> systematics are silently dropped or reported as missing.

#### Low-pT scale factors (`LOWPT=true`)

The pipeline can measure SFs for jets down to 15 GeV instead of 30 GeV. Set
`LOWPT=true` consistently for **every** step from 03 onwards:

```bash
LOWPT=true bash 03_run_sf_ttbar_kin_runner.sh   # jets from 15 GeV
LOWPT=true bash 05_train_bdt_xgboost.sh
LOWPT=true bash 06_apply_bdt_xgboost.sh
LOWPT=true bash 07_make_templates.sh
LOWPT=true bash 08_run_fit_combine.sh           # or 08_run_fit_roofit.sh
```

**`LOWPT` is defined in exactly one place: `000_common.sh`.** Every step sources
that file and reads `LOWPT` / `LOWPT_TAG`; no step assigns `LOWPT` itself. Step 03
derives the workflow's `selectionModifier` from it as well, so the jet threshold
baked into the arrays and all downstream paths are driven by the same switch and
cannot disagree. (Previously `selectionModifier` was a second, independent
hard-coded switch in step 03 — setting only one of the two gave low-pT output
paths filled with nominal arrays, with no error.)

The two step-08 Combine scripts are the one documented exception: they operate
entirely inside `output/` and never need `BASEDIR_ARRAYS`, so they do not source
`000_common.sh` and re-derive `LOWPT_TAG` locally with identical logic.

`000_common.sh` redirects `BASEDIR_ARRAYS` to the `_lowpt` tree and exports
`LOWPT_TAG`, so every step writes to a separate `_lowpt` output path and low-pT
results never overwrite nominal ones. The tagged paths are:

```
<arrays>_lowpt/                                       # step 03 arrays
<bdt>/<CAMPAIGN>_xgboost_lowpt/                       # step 05 model
<arrays_bdt>/<CAMPAIGN>_<YEAR>_xgboost_lowpt/         # step 06 BDT arrays
condor_templates/<CAMPAIGN>_<YEAR>_lowpt/             # step 07 job fragments
output/fit_results/<CAMPAIGN>_<YEAR>_lowpt/           # step 07 templates
output/combine_{datacards,fits}/<CAMPAIGN>_<YEAR>_lowpt/…
output/condor_combine/<CAMPAIGN>_<YEAR>_lowpt/…
output/scale_factors/<CAMPAIGN>_<YEAR>_lowpt/…        # step 08 SFs, JSON, plots
```

The `condor_templates/` entry matters more than it looks: that directory holds
the per-job template fragments which step 07 merges with
`hadd templates_*.root`. Untagged, a low-pT run would drop its fragments beside
leftover nominal ones and hadd would silently merge both.

**Plots and summary reports** follow the active binning automatically — the pT
ranges come from `slicebins`, which the fit writes into the results pickle, and
the fit-plot captions are set from the same shared module (the C++ defaults only
cover the 7 nominal slices, so the two extra low-pT plots would otherwise have a
blank pT label).

**pT binning.** All stages take the binning from `scripts/sfb_binning.py`, the
single source of truth (previously it was copy-pasted into five files, which made
a low-pT run silently impossible — the 15–30 GeV jets matched no slice and were
dropped):

| Mode | Slices | Binning |
|---|---|---|
| nominal | 7 | 30–50, 50–70, 70–100, 100–140, 140–200, 200–300, 300–600 |
| `LOWPT=true` | 9 | **15–20, 20–30**, then as above |

Two safeguards catch a mismatched configuration:

- The template step **stamps the binning into the ROOT file** and
  `create_datacards.py` verifies it. Since histogram names carry only the slice
  *index* (`b_pass1_slice0`), reading a nominal file in low-pT mode would
  otherwise silently relabel 30–50 GeV as 15–20 GeV. A mismatch is now a hard
  error. Files created before this check carry no stamp and only warn.
- The template filler counts jets falling below the lowest slice edge and warns
  loudly, which is exactly the signature of low-pT arrays processed with the
  nominal binning.

**20–30 GeV bin.** In nominal runs this bin is *extrapolated* from the 30 GeV bin
by `csv2jsonpog.py --fill-20-30-from-30` (with the uncertainty inflated by
`--unc-factor`). In a low-pT run it is genuinely measured, so all three step-08
scripts drop that flag automatically when `LOWPT=true`.

#### ⚠️ Breaking change (2026-08): hard-coded mistag rates removed from the RooFit fit

**RooFit scale factors produced from 2026-08 onwards are not comparable with
earlier ones.** The change is largest at the loose working points.

`TTbarSFbFitTools.cc` used to initialise the non-b (c+light) scale factor `sf1`
with a hard-coded per-working-point `mistagrate` (0.10, 0.01, 0.001, 0.0005,
0.0001) and then hold it constant. But `sf1` multiplies the non-b template's own
integral — it is a scale factor on an already-complete yield, exactly like `sf0`
for the b template (correctly initialised to 1). The mistag probability is
already contained in the template, so this applied it a second time and
suppressed the non-b component by a factor of 10 (WP1) to 10⁴ (WP5). The rates
were also shared across all taggers and eras, so they could not have been right
for each of them.

`sf1` now starts at 1. The old block is kept commented out in
`scripts/fit_roofit/TTbarSFbFitTools.cc` with the full explanation.

Effect on SF_b (Summer24, UParTAK4B, identical templates, first pT slice):

| WP | before | after | shift |
|---|---|---|---|
| 1 | 1.2478 | 1.0795 | −13.5% |
| 2 | 1.0081 | 0.9773 | −3.0% |
| 3 | 0.9301 | 0.9250 | −0.5% |
| 4 | 0.9139 | 0.9111 | −0.3% |
| 5 | 0.8562 | 0.8558 | −0.04% |

The fix is confirmed by the independent CMS Combine implementation, which never
had this factor. On the same templates, RooFit vs Combine over 35 WP × pT bins:

| | max abs diff | rms |
|---|---|---|
| before | 0.1697 | 0.0330 |
| after | **0.0105** | **0.0033** |

With the models otherwise matched (non-b fixed in both) the two independent
implementations agree to ≤ 1×10⁻⁴ — i.e. they become the same fit. This is the
strongest available cross-check that the new behaviour is the correct one.

#### Tagger selection

The tagger is selected by uncommenting one line in the tagger block near the top of `07_make_templates.sh` (and in the step-08 script you run):

```bash
# b-tagging SF  (Run 2 UL — DeepJet)
# TAGGER_KEY="btagDeepFlavB"; ...

# b-tagging SF  (Run 3 — UParT)
# TAGGER_KEY="btagUParTAK4B"; ...

# c-tagging b-efficiency  (Run 3 — UParT CvL+CvB)
TAGGER_KEY="btagUParTAK4CvL_CvB"; ...   ← active
```

#### BDT arrays path

The BDT arrays path is selected by uncommenting one line in the path toggle block:

```bash
BASEDIR_FIT="${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}"           # TMVA BDT
# BASEDIR_FIT="${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}_xgboost" # XGBoost BDT
```

This setting is automatically propagated to the HTCondor template creation script.

Two important fitter options are configured at the top of the script:
- **`--hdamp-source weight`** (default): uses the ML-predicted per-event hdamp reweighting factors (`weight_syst_hdampMLUp/Down`) from the nominal MC instead of running separate template jobs for the dedicated hdamp samples. Set to `sample` to fall back to the dedicated Hdamp-158/418 MC samples.
- **`--pdf-mode combined`** (default): uses the combined PDF+αs uncertainty (`PDFaS`) as a single nuisance parameter. Set to `split` to treat PDF and αs variations independently.

#### Minor (non-tt̄) backgrounds

Set `INCLUDE_MINOR=true` (default) near the top of `07_make_templates.sh` to add the
minor MC backgrounds (single top, diboson, semileptonic tt̄, …) as a **fixed** template
in the fit. When enabled and the minor BDT arrays are present, the script runs
`scripts/fit_roofit/compute_minor_norm.py`, which computes a per-sample normalisation

```
s_m = (xsec_m / sumw_m) / (xsec_tt / sumw_tt)
```

from the BTVNanoCommissioning cross-section database and the `TotalEventWeight` sums,
writing it to `output/fit_results/<CAMPAIGN>_<YEAR>/minor_norm_<CAMPAIGN>_<YEAR>.yaml`.
Each minor sample then enters the fit at the correct level **relative to** tt̄ (the tt̄
templates are unchanged). Set `INCLUDE_MINOR=false` for a tt̄-only fit.

Because the fit is fraction/shape-driven (the overall MC normalisation cancels in the
efficiency ratio), only the *relative* normalisation of the minor background matters. It
is held fixed (scale factor 1) with no dedicated systematic. The same handling is
mirrored in the HTCondor path (`07a_submit_templates_condor.sh` + `template_worker.py`).

The **Combine fit** supports the same backgrounds: set `INCLUDE_MINOR=true` (default) in
`08_run_fit_combine.sh`. Because it reads the very same template file, `s_m` is already
baked into the histograms and **no normalisation step runs in that flow** —
`compute_minor_norm.py` is not invoked. The minor background is added as a third, fixed
datacard process (`b`, `nonb`, `minor`) with no shape systematics and no rate parameter.
Two guarantees mirror the RooFit model: minor is **excluded** from the MC b-efficiency
`ε_b^MC`, and `FLOAT_NONB`'s `SF_nonb` rate parameter does **not** scale it, so its
cross-section-derived normalisation stays fixed. Unlike RooFit, the Combine flow also
normalises total MC to data, and minor is included in that factor. Minor-enabled outputs
carry a `_minor` path suffix (composing to e.g. `_floatnonb_minor`), so they never
overwrite tt̄-only results. Template files created before minor support simply degrade to
a tt̄-only fit with a warning.

#### Template creation: serial vs HTCondor

The template creation step (filling ~5 000 histograms from millions of events) is by far the most time-consuming part. The script provides a toggle at the top:

```bash
USE_HTCONDOR=true   # parallelise via HTCondor (DESY bird), ~20 min
USE_HTCONDOR=false  # serial in-process, ~12 h
```

- **`USE_HTCONDOR=true`** (default): exports `CAMPAIGN`, `YEAR`, `LUMI` and calls `07a_submit_templates_condor.sh`, which splits the work into ~30 HTCondor jobs, waits for completion, and merges the per-job ROOT files with `hadd`. The fit then runs with `--recycleTemplates`.
- **`USE_HTCONDOR=false`**: if a template file already exists it is reused (`--recycleTemplates`); otherwise templates are created serially in the same process.

#### 07a. HTCondor template creation (`07a_submit_templates_condor.sh`)

This helper script is called automatically by `07_make_templates.sh` when `USE_HTCONDOR=true`. It can also be run standalone:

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

When called from `07_make_templates.sh`, the campaign settings (`CAMPAIGN`, `YEAR`, `LUMI`) are inherited from the environment. When run standalone, the defaults in the script are used.

#### Post-processing

After the fits, the script:
1. Creates a b-tagging scale factor summary (`createSFbSummaryReport.py`)
2. Converts the results from CSV to POG JSON with metadata, including working point definitions from `metadata/taggers_<CAMPAIGN>.json` (`csv2jsonpog.py`)
3. Produces quick validation plots for several working points (L, M, T, XT, XXT)

Outputs are written under `output/fit_results/<CAMPAIGN>_<YEAR>` and `output/scale_factors/<CAMPAIGN>_<YEAR>/<TAGGER>`.

---

## Low-pT scale factors

Step 03 can be run with `SELECTION_MODIFIER="lowpt"` to select jets from 15 GeV
instead of the nominal 30 GeV. The workflow writes those arrays to a **parallel
tree** — `.../sfb-ttkinfit/arrays_lowpt/` instead of `.../sfb-ttkinfit/arrays/`
(see `out_dir_base` in
`BTVNanoCommissioning/src/BTVNanoCommissioning/workflows/sf_ttdilep_kin.py`).

To run the rest of the chain on those arrays, set `LOWPT=true`. The switch lives
in `000_common.sh`, which every step sources, so it only has to be set once:

```bash
LOWPT=true source 05_train_bdt_xgboost.sh   # or 05_train_bdt_tmva.sh
LOWPT=true source 06_apply_bdt_xgboost.sh   # or 06_apply_bdt_tmva.sh
LOWPT=true bash   06a_submit_bdt_condor.sh  # HTCondor variant
LOWPT=true bash   07_make_templates.sh
LOWPT=true bash   08_run_fit_roofit.sh
LOWPT=true bash   08_run_fit_combine.sh     # or 08a_submit_combine_condor.sh
```

Export it once (`export LOWPT=true`) to apply it to a whole session.

`000_common.sh` redirects `BASEDIR_ARRAYS` to the `_lowpt` tree and exports
`LOWPT_TAG="_lowpt"`. Every step appends that tag to its own outputs, so a
low-pT run never overwrites the nominal one at any stage:

| Step | Nominal | Low-pT |
|---|---|---|
| 05 TMVA models | `<BDT>/<C>` | `<BDT>/<C>_lowpt` |
| 05 XGBoost models | `<BDT>/<C>_xgboost` | `<BDT>/<C>_xgboost_lowpt` |
| 06 scored arrays (TMVA) | `<ARRAYS_BDT>/<C>_<Y>` | `<ARRAYS_BDT>/<C>_<Y>_lowpt` |
| 06/06a scored arrays (XGB) | `<ARRAYS_BDT>/<C>_<Y>_xgboost` | `<ARRAYS_BDT>/<C>_<Y>_xgboost_lowpt` |
| 07/07a templates | `output/fit_results/<C>_<Y>` | `output/fit_results/<C>_<Y>_lowpt` |
| 08 RooFit / Combine SFs | `output/scale_factors/<C>_<Y>/...` | `output/scale_factors/<C>_<Y>_lowpt/...` |
| 08/08a datacards, fits, condor | `output/combine_*/<C>_<Y>/...` | `output/combine_*/<C>_<Y>_lowpt/...` |

The two step-05 training scripts check their input directory up front and stop
with an explicit message if the low-pT arrays for that campaign have not been
produced yet.

**Note:** `08_run_fit_combine.sh` and `08a_submit_combine_condor.sh` do not
source `000_common.sh` (they work entirely inside `output/`), so they derive
`LOWPT_TAG` themselves from the same `LOWPT` variable. Keep the two definitions
in sync if you change the naming convention.

## Charm-tagger b-efficiency (mistag rates)

### Working point definitions for charm tagging

Charm-tagger working points are defined by a simultaneous cut on two discriminants:

- **CvL** = P(c) / (P(c) + P(light)): separates charm from light jets
- **CvB** = P(c) / (P(c) + P(b)): separates charm from b-jets

A jet passes a charm WP if and only if `CvL > threshold_CvL` **and** `CvB > threshold_CvB`.

Because b-jets have low CvB by construction, only a small fraction of b-jets pass the charm WP selection. The ratio of the fraction that does in data vs MC is the **b-jet efficiency scale factor** (SF_b) for the charm tagger. It is one of the three components needed to correctly apply charm-tagger SFs in an analysis (alongside SF_c and SF_udsg, which come from dedicated measurements).

### Supported campaigns and working points

Charm WP thresholds are available for **`Summer24`** and **`Prompt25`**. The thresholds are defined in `metadata/charm_taggers_<CAMPAIGN>.json` and match the BTVNanoCommissioning definitions:

| WP | CvL threshold | CvB threshold |
|---|---|---|
| Loose | 0.086 | 0.233 |
| Medium | 0.291 | 0.457 |
| Tight | 0.650 | 0.421 |
| ExtraTight | 0.810 | 0.736 |

The working point definitions are provided here:

- 2025: [`2025_Summer24/wp/wp_database_ctagging.yml`](https://gitlab.cern.ch/cms-btv/btv-scale-factors/-/blob/master/2025_Summer24/wp/wp_database_ctagging.yml?ref_type=heads)
- 2024: [`2024_Summer24/wp/wp_database_ctagging.yml`](https://gitlab.cern.ch/cms-btv/btv-scale-factors/-/blob/master/2024_Summer24/wp/wp_database_ctagging.yml?ref_type=heads)


### Method

The measurement is identical to the standard b-tagging SF derivation: ttbar dilepton events, kinematic BDT discriminant as the fit variable, RooFit template fit. **No changes are needed to any step before step 07.** The BDT does not use any tagging discriminant, so the same trained model and BDT-augmented arrays are reused unchanged.

The only difference is how pass/fail categories are defined:

| | b-tag SF | c-tag b-efficiency |
|---|---|---|
| Pass | `BvsAll > threshold` | `CvL > th_CvL` **and** `CvB > th_CvB` |
| Fail | otherwise | otherwise |

Mixed regions (e.g. CvL pass but CvB fail) are subsumed into fail, giving two categories as in the b-tagging case.

### Running the charm-tagger measurement

No extra steps are needed before step 07. In `07_make_templates.sh` (and the step-08 script), activate the charm-tagger line and run:

```bash
bash 07_make_templates.sh
bash 08_run_fit_roofit.sh
```

The `c-tagging b-efficiency` tagger line is selected by commenting/uncommenting the relevant line as described in [Tagger selection](#tagger-selection).

The script automatically:
- Uses `metadata/charm_taggers_${CAMPAIGN}.json` for WP thresholds
- Creates templates with 2D pass/fail masks applied per jet
- Fits for SF_b across 4 WPs × 7 pT bins
- Writes results to `output/scale_factors/<CAMPAIGN>_<YEAR>/UParTAK4CvL_CvB_roofit/`
